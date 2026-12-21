# Frequently Asked Questions

Plain answers. For the full walkthrough, see [USER_GUIDE.md](USER_GUIDE.md).
Spanish / Haitian Creole summaries: [USER_GUIDE_ES_HT.md](USER_GUIDE_ES_HT.md).

---

## Why was my post held? Why did it not publish?

Read the reason shown on the post. The common reasons are:

1. **The quality check (self-judge) failed it.** This check always runs. It
   cannot be turned off. It holds posts that are too weak to publish: a
   carousel slide with only a title, a video with captions but no real visual,
   captions too fast to read, a near-duplicate of a recent post, or text with
   no real payoff. Fix the content and try again. The hold is the system
   protecting your Page, not losing your post.
2. **Approval is ON and it is waiting for you.** Approval is OFF by default
   (agents post on their own). But if you or an admin turned it on, drafts wait
   until a person approves them. Check your drafts.
3. **Daily quota used up.** See "What is the daily quota?" below.
4. **Page token problem.** The Page needs reconnecting. Go to **Pages** and
   reconnect. Your agent and settings stay.
5. **The agent is paused.** Resume it if you want it to post.
6. **Publishing failed at Meta.** The post shows the failure. A notification
   also tells you. Fix the cause, then retry. If delivery is uncertain, check
   Facebook itself before retrying, so you do not post twice.

A held post is not deleted. It stays where you can see it, with its reason.

## How do you stop title-only carousels and caption-only videos?

These were real failures once. The system now blocks them on purpose:

- **Carousel:** Every slide — cover, body, and end — must carry real body text,
  not just a heading. If the AI returns a title-only slide, the app tries once
  to repair it. If it still has no body, generation fails with a clear error
  instead of shipping empty slides. The quality check hard-fails title-only
  slides, and the slide design draws the body text, shrinking it to fit.
- **Video:** A video must have a real visual layer. The app tries, in order:
  AI-generated art, then locally made motion art. If neither works, it fails
  honestly. It does not publish captions over a blank or flat background and
  call it a video. A caption-only check runs when the video is made, when it is
  judged, and again before publishing.
- **Captions:** Captions that are far too fast, too long per line, or too low in
  contrast hard-fail the render. Borderline captions pass with a warning and
  the reasons recorded.
- **Duplicates:** A post that is almost the same as a recent post is held.

No check is perfect. Still look at your slides and video frames yourself,
especially for a new agent or a new template.

## Facebook posted but Instagram did not. What now?

This is the most common cross-post failure. Instagram has to download the
media file itself. If it cannot, Meta returns an error (often code 2207076,
"media download failed"). Causes include: the server was asleep and too slow
to answer, the media link was rejected, the video was not finished processing,
the Instagram account is not professional or not linked to the Page, or the
file itself has a problem.

What to do:

1. Open the post. Read the Instagram error shown there.
2. **Check Instagram itself first.** If the post actually landed, do not retry.
3. If it is not there, use **Retry Instagram** on the post. It retries Instagram
   only. Facebook is never re-sent, so you will not get a duplicate Facebook
   post.
4. If retry keeps failing, check that Instagram is a professional account
   linked to the Page, then reconnect the Page. A fresh render of the video can
   also fix a bad file.

Other Instagram facts:

- New agents cross-post to Instagram by default. Older agents stay OFF until
  you turn it on.
- Long captions are shortened to Instagram's limit, and the post is marked as
  shortened.
- Instagram carousels take 2 to 10 images.
- Instagram numbers (reach, saves) show "not measured yet" until Meta approves
  the Instagram insights permission. That is separate from posting.

## Why can't I use Facebook Login? What is Meta App Review?

Meta must approve this app's permissions before people with no role in the app
can use Facebook Login. Until approval, only app admins, developers, and
testers can use Facebook Login. Everyone else can connect with the manual
token flow. This is Meta's gate, not your mistake.

Features built but blocked until Meta approves more permissions:

- Private message (DM) when someone comments a keyword.
- Reading Instagram numbers (reach, likes, saves).
- Tracking competitor Pages you do not manage.

The app labels these as blocked and sends or reads nothing for them until Meta
grants permission. It does not scrape or invent numbers to fill the gap.

## What are the media storage caps?

Stored media (images, videos, renders) has hard caps:

- **32 MiB per file.**
- **350 MiB total** across all users.
- **175 MiB per user.**

When a cap is hit, the new upload or render is refused with a clear message
saying which cap. Existing files are **never deleted behind your back** to make
room. Delete media you no longer need, or ask the operator about larger
storage.

Separate limit: **uploads are capped at 16 MB per file** in the Studio. A
bigger file is refused before it is stored. Make it smaller and try again.

Workspace export includes media bytes only up to 3 MiB total. Files past that
are listed with a fingerprint, not dropped silently. A big media library
restores from the operator's database backup, not from the export file. See
[BACKUP_RESTORE.md](BACKUP_RESTORE.md).

## What is the daily quota?

Each account can generate a limited amount per day. Defaults: **100 text
generations** and **25 image generations** per day. The count resets at
midnight in your time zone.

- Attempts count, not only successes. This stops runaway loops from burning
  provider limits.
- If a render is interrupted by a server restart, that job's quota is refunded.
- Only an admin can raise your limits.
- Hitting the quota stops new generation until reset. Posts already made and
  scheduled can still publish.
- You get a notification when quota is almost used up, and when it is used up.

Note: free AI providers (Gemini, Groq) also have their own daily limits. You
can hit the provider's limit before this app's quota. Generation then pauses
until the provider resets.

## Why is generation slow? What is the gateway delay?

It depends on your AI setting (Account → AI):

- **Muse gateway:** No API key needed, but requests queue up and are answered
  by the connected Muse agent. Seconds to minutes per request is normal. It
  suits scheduled posts, not instant click-and-wait work. If the gateway agent
  is not running, requests wait, then fail honestly. They do not fake a result.
  The queue is capped (per user and overall) so one user cannot fill it.
- **Gemini or Groq free key:** Direct to the provider. Much faster. Free tiers
  have daily limits.
- **OpenAI / Anthropic key:** Direct to the provider. May cost money.

Also, the free hosting server sleeps when idle. The first action after a quiet
spell can take about 40 seconds while it wakes. That is a wake-up, not a hang.
Video renders on the free tier are deliberately kept light so they do not crash
the small server. A render that is interrupted by a restart is marked as
interrupted, its quota is refunded, and you can resume or re-run it.

## My Page stopped working. How do I reconnect the token?

Go to **Pages** and reconnect the Page (Facebook Login again, or the manual
token flow if that is how you connected). Reconnecting replaces the stored
token. Your agent, drafts, templates, and settings stay as they are.

Reconnect when you see a token warning in the app or a notification. Tokens
expire, and Facebook can revoke access when you change your password, remove
the app in Facebook settings, or lose your role on the Page. Make sure you
still manage the Page on Facebook, and that Instagram is still linked if you
cross-post.

Disconnecting a Page is different: it deletes the stored token right away and
stops posting to that Page. Published posts stay on Facebook.

## How do I delete my data?

Three routes:

1. **Disconnect a Page** in the app. Its token is deleted immediately.
2. **Account data deletion:** follow the **Data Deletion** page in the app, or
   email the contact shown there from your account email. Deletion is completed
   within 30 days of a verified request, with confirmation.
3. **Remove the app in Facebook settings.** Meta can then notify the app, which
   deletes the Facebook connection data it holds: Page tokens, linked Instagram
   ids, and comments and numbers fetched from Meta. Agents are paused and
   queued posts are cancelled. Pages connected by manual token cannot be
   matched this way until reconnected through Facebook Login — disconnect them
   in the app instead.

Posts already published on Facebook or Instagram stay there. The app cannot
delete them for you after disconnecting. Delete them on Facebook or Instagram.

Exports never contain tokens or AI keys, so an export file is safe to keep as
your own copy. See [USER_GUIDE.md](USER_GUIDE.md) section 13 for backup and
restore.

## What does this cost? What is free, what is cheap?

The system is built to run free or cheap. No paid service is required.

- **Hosting:** free tiers (frontend, backend, database). Trade-off: the backend
  sleeps when idle (about 40 seconds to wake), memory is small (renders are
  kept light), and storage caps are real (see media caps above).
- **Text AI:** Muse gateway (no key), or a free Gemini key, or a free Groq key.
  OpenAI and Anthropic keys are optional and may bill you directly.
- **Voice:** free narration by default (edge-tts), with fallbacks. If narration
  fails, the app says so instead of shipping silence.
- **Templates:** quote cards and designs are drawn by the app itself. No AI
  image cost for quote-with-text posts. AI art is used only where a template
  needs a visual and a provider is configured.
- **Scheduling clock:** a free scheduled job wakes the system every few minutes
  to publish due posts and run agents.

Costs you might choose to add later: a paid AI key, a bigger server (no sleep,
faster renders), or bigger media storage. None of these is required to run.
Provider prices and free-tier limits change. Check the provider before you
depend on a limit.

## Does a person approve posts before they publish?

Only if approval was turned ON. The default is autonomous: the agent publishes
after the quality check passes, with no human approval. An admin can turn
approval on for everyone, and each agent can have its own setting. The quality
check (self-judge) always applies either way.

Auto-reply to comments is the opposite default: OFF. Nothing replies on its own
until you enable it and set rules for that agent. Every automatic reply passes
the quality check, respects an hourly cap, and is logged.

## Why does Analytics say "not measured yet" instead of zero?

Because zero would be a lie. If Meta has not returned numbers for a post yet,
the app says "not measured yet" and leaves that post out of averages. Instagram
numbers stay "not measured yet" until Meta approves the Instagram insights
permission. Best-time-to-post says "not enough data" until enough measured
posts exist. Honest gaps beat fake precision.


## How do I get help inside the app? What are the shortcuts?

Press **?** anywhere for searchable help (held posts, Instagram retries,
quota, clone, undo…). **Ctrl/⌘ K** or **/** searches screens and actions —
quick actions, pinned and recent show before you type. Star a sidebar row
to pin it; Recent remembers where you have been. Keyboard: `g` then a
letter jumps (`g s` Studio, `g m` Comments, `g l` Scheduler, `g n`
Notifications, `g i` Ideas, `g j` Series, `g w` Growth, `g u` Account).
Comments/approvals: `j`/`k` move, `x` select, `a` approve, `i` ignore
(comments), `Shift+A` select all. Shortcuts pause while you type. Small
**?** tooltips next to controls explain them in place (tap works too).

## What does Clone copy? Why is the copy paused?

**Clone** (Agents / Influencers lists) copies the full configuration in one
click: Pages, persona/voice, templates, caption styles, watermark,
guardrails, topic sources and keywords. It does **not** copy posts or
history, and the copy **starts paused** on purpose — so two agents never
post the same thing while you rename/tweak it. Activate it when ready.
Creating from scratch is also faster now: wizard **presets** set mix,
frequency and voice in one click, and **Skip to review** jumps past
optional steps (name + Page is enough; defaults stay editable).

## I refreshed and lost my form / deleted something by mistake

Long forms (agent/influencer editors and the create-agent wizard, Studio, Topics) **autosave a draft**
on this device — reopen the form and use the **Restore** banner; saving
clears the draft. Deletes of topics, ideas, series, caption presets,
media-pool items and similar show an **Undo** toast: the delete only
commits when the toast expires (~8 seconds), so Undo fully cancels it.
Security actions are the exception — revoking an API key, deleting a
webhook, or removing a team member asks to confirm and applies immediately,
so a revoked key never stays live during an undo window. Held/failed posts
are never deleted for you; they stay visible with their reason.

## A page failed to load / I went offline. Is my data lost?

No. A failed page offers **Try again** in place (no full reload), and if
you went offline it retries by itself when the connection returns. Slow
once-then-fine is the free server waking (a "Waking the server up" banner
counts the seconds, up to about a minute, also on the sign-in screen) —
keep the page open and wait rather than re-submitting, so you do not
create duplicates. If an action's result is
uncertain (for example a publish that timed out), check Facebook/Instagram
itself before retrying.

## Can I use the app in Spanish or Haitian Creole?

Yes. Tap **EN**, **ES** or **HT** at the top of the screen (a small language
menu on phones; also on the sign-in screen and in Account). Menus, buttons
and more screens switch language, and the choice is saved on this device.
Anything not translated yet (including the in-app help answers) stays in
English — nothing breaks. This does **not** change the language your posts
are written in: that is set per agent, and each Page can override it. A post
clearly written in the wrong language for its agent/Page is held by the
quality check, with the reason shown. Short
guides: [USER_GUIDE_ES_HT.md](USER_GUIDE_ES_HT.md) (resumen en español /
rezime an kreyòl ayisyen, with a plain-language glossary).

## "Your session expired" — did I lose my work?

No. You were signed out after being away. Tap **Sign in again** on the
banner: after signing in you return to the exact page and view you were on
(a copied link to a signed-in screen works the same way). Drafts autosaved
on this device are kept — use the **Restore** banner. Secret fields (Page
tokens, passwords) are never autosaved, so re-enter those. Changing your
password signs out your other sessions on purpose.

## Why can't I see webhooks?

Webhooks (under **Notifications**) are **workspace admin/owner only** —
viewers and editors cannot see, add, test or delete them, because the
addresses can carry secrets. Ask a workspace admin; nothing is broken.
Admins: the receiver address must start with `https://`, deliveries are
signed with the secret shown once when you add the webhook, and the
delivery log offers a test send and per-delivery retry.

## Caption burn-in failed. Do I start over?

Usually not. "Burned in" means the caption words are drawn into the video
picture itself. While it runs the job shows as **burning** (progress, not
stuck), and transcription/burn-in counts toward your daily text limit. If
the burn step fails after the words were transcribed, the transcript is
kept — run burn-in again on the same job. If it failed before any usable
transcript was saved, transcribe again first; the message says which. A
burn interrupted by a server restart is recovered and its daily-limit use
refunded.
