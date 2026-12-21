# Meta App Review readiness pack

Status as of 2026-12-19. This is the submission pack for getting the app's
Facebook Login permissions approved for people who hold **no role** in the
Meta app. Until approval, only app admins/developers/testers can complete
Facebook Login; everyone else can use the manual token flow. Nothing in
this document is submitted automatically — a human submits in the Meta
App Dashboard, and no real credentials belong in this file or in the
submission notes beyond the test-user fields Meta itself provides.

App: **Agentic AI Social Media Manager**
Production frontend: `https://agentic-ai-social-media-manager.vercel.app`
Contact email (privacy/terms/data-deletion): `workwithlensepic@gmail.com`

## 1. Permissions: what is requested today, what review must add

Source of truth in code: `FACEBOOK_LOGIN_SCOPES` in
`backend/integrations/facebook/oauth.py`. The connect page
(`/pages/connect`) explains these to the user in plain language before
they click "Connect with Facebook".

### 1a. Requested today (submit for advanced access first)

| Permission | Why — the exact feature that breaks without it | Graph calls |
|---|---|---|
| `pages_show_list` | After Facebook Login, list the Pages the person manages so they can choose which to connect. Without it the connect flow cannot discover any Page. | `GET /me/accounts` |
| `pages_read_engagement` | Read the connected Page's own posts, comments and post insights for the comments inbox and the analytics dashboard (likes/comments/shares/impressions, follower counts). | `GET /{page-id}/posts`, `GET /{post-id}/comments`, `GET /{post-id}/insights`, `GET /{page-id}?fields=fan_count,followers_count` |
| `pages_manage_posts` | Publish the posts/photos/videos/Stories the user created or scheduled with their agent to their own connected Page. This is the core product action. | `POST /{page-id}/feed`, `POST /{page-id}/photos`, `POST /{page-id}/photo_stories`, video upload |
| `pages_manage_engagement` | Post replies to comments on the connected Page when the user enables comment replies for an agent (with an approval/self-judge gate). | `POST /{comment-id}/comments` |
| `instagram_basic` | Discover the Instagram professional account linked to the connected Page (id + username) so the user can cross-post to it. | `GET /me/accounts?fields=instagram_business_account{id,username}` |
| `instagram_content_publish` | Publish feed posts, carousels and Stories to that linked Instagram account at the user's direction. | `POST /{ig-id}/media`, `POST /{ig-id}/media_publish` |

Deliberately **not** requested: `business_management`, any user-profile
permission beyond what Facebook Login returns by default, friends, email,
ads, groups. The app never asks for a Facebook/Instagram password.

### 1b. Not requested today — add only in the release that submits them

These features are built but **blocked and labelled as blocked in the UI**
until the permission is granted; the code verifies the grant live via
`GET /me/permissions` and sends/reads nothing without it. Do not add them
to `FACEBOOK_LOGIN_SCOPES` for general users before approval: unapproved
permissions in the login dialog break or confuse the flow for non-test
users. Add each scope to the tuple in the same change that prepares its
review submission (test users can then grant it for the screencast), and
ship to everyone only after approval.

| Permission / feature | Feature | Code | Graph calls |
|---|---|---|---|
| `pages_messaging` | Comment-to-DM keyword automation: when someone comments a keyword the Page owner configured (e.g. "GUIDE"), send them one private reply with the link. Default OFF per agent, self-judge gated, one DM per comment, hourly cap, fully audited. | `backend/engagement/dm_automation.py` | `POST /{page-id}/messages` with `recipient={"comment_id": …}`, `messaging_type="RESPONSE"` |
| `instagram_manage_messages` (+ `instagram_basic`) | Same comment-to-DM automation for the linked Instagram professional account. Also requires the account's "Allow access to messages" setting ON. | `backend/engagement/dm_automation.py` | `POST /{ig-id}/messages` |
| `instagram_manage_insights` (+ `instagram_basic`) | Read likes/comments/reach/shares/saves for cross-posted Instagram media so Instagram analytics are measured instead of labelled "not measured yet". | `backend/analytics/instagram_insights.py` | `GET /{ig-media-id}/insights?metric=reach,likes,comments,shares,saved` |
| **Page Public Content Access** (feature, on top of `pages_read_engagement`) | Competitor tracking: read another Page's *public* name, fan/follower counts, talking-about count and recent public post engagement summaries, for Pages the user does not manage. Blocked snapshots are recorded as blocked with the reason — no numbers are invented, and nothing is scraped. | `backend/analytics/competitors.py` | `GET /{page-id}?fields=name,fan_count,followers_count,talking_about_count`, `GET /{page-id}/posts?fields=created_time,shares,reactions.summary(true),comments.summary(true)` |

Suggested staging: **Submission 1** = the six permissions in 1a (the
product as it works today). **Submission 2** = `pages_messaging` +
`instagram_manage_messages` + `instagram_manage_insights` + Page Public
Content Access, after adding those three scopes to
`FACEBOOK_LOGIN_SCOPES` and recording the messaging/competitor scenes
below. Meta may also require Business Verification before advanced
access for messaging/public-content — check the dashboard prompt; that is
an owner task, not a code task.

## 2. App settings checklist (Meta App Dashboard)

- [ ] App name, icon (download `/app-icon-1024.png` from the live site,
      1024×1024, generated from `frontend/web/src/lib/app-icon.ts`),
      category, contact email set.
- [ ] Privacy Policy URL: `https://agentic-ai-social-media-manager.vercel.app/privacy`
- [ ] Terms of Service URL: `https://agentic-ai-social-media-manager.vercel.app/terms`
- [ ] User Data Deletion: **Data Deletion Callback URL**
      `https://agentic-ai-backend-nffo.onrender.com/facebook/data-deletion-callback`
      (backend host; the instructions page
      `https://agentic-ai-social-media-manager.vercel.app/data-deletion`
      remains the human-readable Data Deletion Instructions URL — see §5).
- [ ] Facebook Login product added; Client OAuth Login + Web OAuth Login
      ON; Valid OAuth Redirect URIs contains exactly
      `https://agentic-ai-social-media-manager.vercel.app/pages/connect/callback`
      (must match `META_OAUTH_REDIRECT_URI` character for character).
- [ ] Backend env: `META_APP_ID`, `META_APP_SECRET` (backend only, never
      `NEXT_PUBLIC_*`), `META_OAUTH_REDIRECT_URI` as above.
- [ ] App mode: keep Development until approval; add reviewers' test
      users under App Roles → Test Users if Meta asks for them in the
      submission form (provide credentials only in Meta's own fields).
- [ ] Each permission in the submission has: a plain-language use-case
      description (§1 wording), step-by-step reviewer instructions (§3),
      and a screencast (§4) showing that permission being used.

## 3. Reviewer test instructions (paste into the submission)

Placeholders in `<…>` are filled in Meta's test-user fields at submission
time — never commit real passwords anywhere.

> **What the app does.** Agentic AI Social Media Manager lets a person
> connect Facebook Pages they manage (and each Page's linked Instagram
> professional account), create an AI agent/influencer for the Page,
> generate and schedule posts, publish them to the Page/Instagram, view
> and reply to comments, and see engagement analytics. The app only acts
> on Pages the signed-in user connects, only with the permissions below.
>
> **Test account.** Sign in to the app at
> `https://agentic-ai-social-media-manager.vercel.app/login` with
> username `<REVIEWER_APP_EMAIL>` and password `<REVIEWER_APP_PASSWORD>`
> (provided in the test-user fields). This account already has one
> connected test Page with sample posts so analytics/comments are visible
> immediately. To test the full connection flow from scratch, use the
> Facebook test user `<REVIEWER_FB_TEST_USER>` / `<REVIEWER_FB_PASSWORD>`,
> who manages the test Page `<TEST_PAGE_NAME>` with linked Instagram
> professional account `<TEST_IG_USERNAME>`.
>
> **Steps.**
> 1. Sign in to the app. Open **Pages → Connect** (`/pages/connect`).
>    Read "What you are granting" — it lists every permission and why.
> 2. Click **Connect with Facebook**. In the Meta dialog, sign in as the
>    Facebook test user and grant the requested permissions
>    (`pages_show_list`, `pages_read_engagement`, `pages_manage_posts`,
>    `pages_manage_engagement`, `instagram_basic`,
>    `instagram_content_publish`).
> 3. Back in the app you land on the callback page and see the Pages the
>    test user manages. Select `<TEST_PAGE_NAME>` and confirm. The Page
>    (and its linked Instagram account) now appears under **Pages**.
>    *(Proves `pages_show_list` + `instagram_basic`.)*
> 4. Open **Influencers/Agents**, create an agent for that Page (or open
>    the existing one), generate a draft post, review it, and click
>    publish. The post appears on the test Page and, with cross-posting
>    on, on the linked Instagram account.
>    *(Proves `pages_manage_posts` + `instagram_content_publish`.)*
> 5. As a second test user, comment on that post on Facebook. In the app,
>    open **Comments**: the comment is listed. Reply from the app (or
>    approve the agent's suggested reply); the reply appears under the
>    comment on Facebook. *(Proves `pages_read_engagement` +
>    `pages_manage_engagement`.)*
> 6. Open **Analytics**: post likes/comments/shares/impressions and
>    follower counts for the connected Page are shown; anything not yet
>    measured is labelled "not measured yet", never shown as zero.
>    *(Proves `pages_read_engagement` for insights.)*
> 7. **Submission 2 only:** enable comment-to-DM for the agent with keyword
>    `GUIDE`, comment `GUIDE` on the post as the second test user, and
>    observe one private message arrive with the configured link; the app
>    shows the audited send. *(Proves `pages_messaging` /
>    `instagram_manage_messages`.)* Open the competitor tracker, add a
>    public Page the test user does not manage, refresh, and observe its
>    public follower count and recent-post engagement. *(Proves Page
>    Public Content Access.)* Open Analytics and observe measured
>    Instagram likes/comments/reach for the cross-posted media.
>    *(Proves `instagram_manage_insights`.)*
> 8. **Deletion:** open **Pages**, disconnect the test Page — its stored
>    token is deleted immediately. Full account/data deletion steps are
>    at `https://agentic-ai-social-media-manager.vercel.app/data-deletion`.
>
> **Data handling.** Page access tokens are stored encrypted server-side
> and never sent to the browser. The long-lived user token is not stored
> at all. Disconnecting a Page deletes its token. Privacy policy, terms
> and data-deletion instructions are linked from the login and connect
> pages. Content may be AI-generated at the user's direction; agents can
> be set to require the owner's approval before publishing.

## 4. Screencast script (< 5 minutes, one take, narrated or captioned)

Record at 1080p, browser zoom readable, no real user data — test Page
only. Total target ≈ 4:30.

| Time | Scene | Show / say |
|---|---|---|
| 0:00–0:20 | Landing + login | App name, sign in with the reviewer app account. "This is Agentic AI Social Media Manager…" |
| 0:20–0:50 | `/pages/connect` | Scroll the "What you are granting" panel; point at each permission line and the Privacy/Terms/Data Deletion links. |
| 0:50–1:40 | Facebook Login dialog | Click Connect with Facebook; show the Meta permission dialog (pause 2s on each permission), grant, return to callback, select the test Page, confirm; Page + linked Instagram appear under Pages. |
| 1:40–2:30 | Create + publish | Open agent, generate a draft, show review/approval, publish; switch to Facebook tab showing the post live on the Page, then Instagram tab showing the cross-post. |
| 2:30–3:10 | Comments | Show a comment arriving in Comments, reply from the app, show the reply live on Facebook. |
| 3:10–3:50 | Analytics | Show measured likes/comments/impressions + follower chart; point at a "not measured yet" label and the Instagram "not measured yet" note (Submission 1) or measured Instagram numbers (Submission 2). |
| 3:50–4:20 | Submission 2 scenes (skip in Submission 1) | Comment `GUIDE` → DM arrives → audited send in app. Competitor tracker refresh on a public Page. |
| 4:20–4:40 | Disconnect + deletion | Disconnect the Page in Pages; open `/data-deletion` and show the three options. End on the connect page. |

Rules: never show tokens, the app secret, or a real person's data; if a
step is slow (generation), narrate what is happening rather than cutting
in a way that hides the permission being used; each requested permission
must be visibly exercised at least once.

## 5. Privacy / terms / data-deletion check

Routes verified in the repo (Next.js app router):

| Route | File | State |
|---|---|---|
| `/privacy` | `frontend/web/src/app/privacy/page.tsx` | Covers collection, Meta data use, encrypted token storage, third parties (Meta, hosting, AI providers), retention, rights, children, contact. Wave 5 added: messaging/competitor/Instagram-insights data, an AI-generated-content & disclosure section, and concrete retention (disconnect deletes token immediately; account deletion within 30 days of verification). |
| `/terms` | `frontend/web/src/app/terms/page.tsx` | Service, account, content ownership, acceptable use (incl. no spam, Meta policy compliance; Wave 5 added the DM-consent rule), Meta platforms, AI-generated content responsibility/disclosure, liability, termination, privacy link, contact. |
| `/data-deletion` | `frontend/web/src/app/data-deletion/page.tsx` | Option A disconnect a Page in-app (token deleted), Option B email request from the account email → deletion within 30 days + confirmation, what is deleted, published content stays on Meta, Option C revoke in Facebook/Instagram settings. Contact email present. |
| `/login` | `frontend/web/src/app/login/page.tsx` | Links Privacy / Terms / Data Deletion. |
| `/pages/connect` | `frontend/web/src/app/(panel)/pages/connect/page.tsx` | Wave 5 added the per-permission explanation, what is NOT requested, token handling, disconnect/revoke, AI-content note, legal links. |
| `/pages/connect/callback` | `frontend/web/src/app/(panel)/pages/connect/callback/page.tsx` | OAuth return route; must match the dashboard redirect URI exactly. |

Shared legal chrome: `frontend/web/src/components/LegalPage.tsx`
(app name, contact email, effective date — bump the date whenever the
legal text changes).

**Data-deletion callback vs instructions URL.** Meta accepts either a
callback URL or a Data Deletion Instructions URL; both now exist. The
callback (`POST /facebook/data-deletion-callback` on the backend) verifies
the `signed_request` HMAC-SHA256 with `META_APP_SECRET`, deletes the
Facebook connection data for the app-scoped user id it carries (stored
Page tokens, linked Instagram ids, the stored app-scoped id, and
comments/analytics/Page metrics fetched from Meta; agents paused, queued
posts cancelled — the app account and user-created content are kept, per
the /data-deletion page), and returns `{url, confirmation_code}` with a
status endpoint at `/facebook/data-deletion-status/<code>`. The mapping
works because Facebook Login now persists the app-scoped user id (GET /me)
on each connected Page. Caveats, stated on /data-deletion: Pages connected
by manually pasting a token, and Pages connected before this shipped
(until reconnected through Facebook Login), have no stored app-scoped id
and cannot be matched by the callback — disconnect/account-deletion covers
them. Register the callback URL above in the dashboard once this is live.
Replay safety: the callback also enforces `issued_at` freshness (at most
7 days old — tolerant of Meta retries and backend downtime — and at most
5 minutes in the future for clock skew) and is idempotent per
(app-scoped id, `issued_at`): an exact redelivery returns the original
confirmation code without deleting again, while a new request from Meta
(new `issued_at`) deletes normally. See OPERATOR_RUNBOOK §6 for the
tradeoff.

**Contact/retention/disclosure summary for the form:** contact
`workwithlensepic@gmail.com`; tokens deleted immediately on disconnect;
account + associated data deleted within 30 days of a verified request;
residual backup copies removed as backups cycle; AI-generated content is
disclosed in Terms §6 and Privacy §6, with owner approval gates available
per agent.

## 6. Pre-submission blockers (owner actions, not code)

1. Business Verification, if the dashboard requires it for the requested
   advanced access (likely for messaging / Page Public Content Access).
2. A reviewer app account + Facebook test user + test Page with linked
   Instagram professional account, seeded with sample posts/comments so
   analytics and comments are non-empty on first login.
3. Record the screencast (§4) against the test Page.
4. For Submission 2: add `pages_messaging`, `instagram_manage_messages`,
   `instagram_manage_insights` to `FACEBOOK_LOGIN_SCOPES` in the
   submission-prep change (and the connect-page copy), verify the DM and
   competitor flows end-to-end with test users, and confirm the Instagram
   account's "Allow access to messages" setting.
5. Confirm the production legal URLs load logged-out and the redirect URI
   matches the dashboard character for character.
