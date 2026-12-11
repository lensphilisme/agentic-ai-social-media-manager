# Phase 3 — First-platform readiness checklists

**Status: PREPARATION ONLY — 2026-11-29.** No platform is enabled, no
developer app has been created, no account has been connected, no API key
exists. This document records what each platform will require *when* the
user picks one, so the decision can be made with the real costs and waits
in view. **No recommendation is made here about which platform to pick
first — that is the user's decision.**

Common to all four: the publish path is already wired through Postiz
(`backend/integrations/postiz.py` → `POST /api/public/v1/posts`; see
`POSTIZ.md`), and Postiz itself is not deployed yet (deploy package:
`postiz/`, guide: `postiz/DEPLOY.md`). The work below is per-platform
developer-app + approval work that Postiz cannot do for us. All four use
**official APIs only — no unofficial posting, ever** (no scrapers, no
headless-browser posting, no third-party unofficial wrappers as a publish
path). English only; no music study (standing scope cuts).

Timelines below are as reported in late 2026 and vary by submission —
rejections restart the clock, so budget for at least one rejection round.
Re-verify against the linked official page at decision time; third-party
guides are cited where the official page publishes no timeline.

## At a glance

| Platform | Developer app / account needed | Approval gate before public posting | Realistic wait (clean first submission) | Cost to start |
|---|---|---|---|---|
| Instagram | Meta developer app + FB Page + IG Professional account | Meta App Review (Advanced Access) per permission + Business Verification | ~2–6 weeks for the permission set; up to 20 business days per review round (Meta, Nov 2026) | $0 (API free) |
| TikTok | TikTok for Developers app + Content Posting API | App review, then a separate Content Posting API audit | Several days–2 weeks per review (TikTok FAQ); ~1–2 weeks for the audit; 13 days in one Sep 2026 case | $0 (API free) |
| X | X developer app at console.x.com | No human review (Nov 2026); pay-per-use credits instead | ~30 min to working credentials; no approval queue | Pay-per-use, prepaid credits (no free tier for new devs) |
| YouTube | Google Cloud project + OAuth client, YouTube Data API v3 | Google OAuth verification + YouTube compliance audit for public uploads / extra quota | OAuth ~3–5 business days (sensitive scopes) per some sources, ~10 business days per others; audit has NO published timeline (reports: weeks–months) | $0 (API free, quota-counted) |

## Instagram

### What the developer app needs

- A **Meta developer app** (developers.facebook.com) with the **Instagram
  API / Instagram Graph API** product added.
- A **Facebook Page** linked to an **Instagram Professional account**
  (Business or Creator — a personal account cannot publish via API).
- A public **privacy policy URL** and terms page, plus a working test
  environment a reviewer can log into.
- Permissions needed for publishing + comment automation (the exact set
  depends on the features used): `instagram_business_basic`,
  `instagram_business_content_publish`, `instagram_business_manage_comments`
  — and `instagram_business_manage_messages` if comment-to-DM automation is
  wanted. Each permission needs its own App Review submission with a
  screencast showing exactly how it is used.
- **Business Verification** (proof the business exists — e.g. utility bill
  or tax document) is required for Advanced Access / posting on behalf of
  accounts the user does not own.

### Review / approval and realistic timelines

- Meta's App Review dashboard states (Nov 2026) **"most submissions are
  reviewed within 20 days"** — doubled from 10 days earlier in 2026.
  Practitioner reports in 2026 put one clean round at roughly 8–13 days,
  and a full permission set with rejections at **2–6 weeks, up to a couple
  of months**. A rejection puts the submission back at the end of the queue,
  so a screencast that skips a step typically costs another 2–3 weeks.
- Business Verification separately takes about **1–2 weeks**.
- Important nuance: an app used **only by people with a role on it** (i.e.
  the user's own accounts) needs no App Review — review is required when
  posting on behalf of accounts the user does not own. So the user's own
  influencer accounts may be connectable sooner than client accounts; do
  not assume either way until the app's access level is checked in the
  dashboard.
- Sources: Meta App Review timing — https://www.tryadeli.com/blog/meta-app-review-time ;
  https://bundle.social/blog/meta-app-review-20-days ;
  https://schedpilot.com/instagram-api-pricing/?lang=en ;
  worked example (13-day approval, Sep 2026) — https://www.mellow.world/hub/blog/instagram-messaging-app-review ;
  https://postproxy.dev/blog/post-to-instagram-via-api/

### What credentials the system will need

| Credential | Where it goes |
|---|---|
| `FACEBOOK_APP_ID` / `FACEBOOK_APP_SECRET` (the Meta app; Instagram has no separate pair in Postiz) | Postiz sidecar `.env` (`postiz/.env.example`) |
| Instagram Professional account + linked FB Page, connected via OAuth | Postiz dashboard (Channels) — after the Meta app is approved |
| `POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY` | Main repo `.env` (unchanged for every platform) |

### What is already wired today

- Postiz supports Instagram publishing (feed, Reels, carousels, stories)
  through the Meta app; our backend client is platform-agnostic (it sends
  an integration id + payload, Postiz routes it).
- Playbook evidence for Instagram formats already exists
  (`docs/VIRAL-PLAYBOOK.md` §1.5–1.6, §6): carousels are the
  highest-engagement format; comment-keyword automation is the conversion
  mechanic — but that automation needs `instagram_business_manage_messages`
  + "Allow access to messages" ON, i.e. the extra permission above.
- Facebook (the sibling Meta platform) is the one live platform today,
  via the Facebook MCP/Graph path — not via Postiz.

### What is NOT ready yet

- No Meta developer app, no Business Verification, no App Review submission.
- No Instagram Professional account linked in Postiz; no channel connected.
- Carousel / comment-keyword plumbing in our own code (P2 scope) is
  specified, not yet built against a live Instagram connection.
- Posting limits to confirm at connect time: Instagram media upload is a
  two-step container-then-publish flow and needs a public URL for media —
  our media must be publicly reachable by Meta at publish time.

## TikTok

### What the developer app needs

- An app in **TikTok for Developers** (developers.tiktok.com) with the
  **Content Posting API** product added and **Direct Post** enabled.
  (Note: TikTok API for Business — business-api.tiktok.com, Accounts API —
  is a separate portal with its own registration review; the creator path
  above is the one Postiz uses via `TIKTOK_CLIENT_ID` / `TIKTOK_CLIENT_SECRET`.)
- Scopes: `video.upload` (upload-to-inbox draft flow) and `video.publish`
  (Direct Post). A real company/product website is required — TikTok's
  review guidelines reject bare landing/login pages.
- A public privacy policy URL, a written description of data handling, and
  a demo video / working demo of the complete OAuth + upload flow,
  including the posting-consent screen (privacy level, Duet/Stitch
  settings, content-disclosure options).
- Sandbox mode exists for pre-review testing (up to 5 sandboxes per app,
  10 target users each).

### Review / approval and realistic timelines

- **Two gates, not one.** (1) App review: TikTok's FAQ says **"several
  days to two weeks"** after submission. (2) A separate **Content Posting
  API audit** before posts can be public.
- **Until the audit passes, everything the app posts is forced to private
  (`SELF_ONLY`) viewing**, limited to at most 5 users in 24 hours. The
  audit checks the posting screen against TikTok's guidelines.
- Realistic total: **~1–2 weeks per clean review**, longer after any
  rejection. One documented case (Sep 2026): filed Sep 5, resubmitted
  Sep 14, approved Sep 18 — 13 days including a resubmission.
- Sources: TikTok App Review FAQ (official) — https://developers.tiktok.com/docs/en/getting-started-faq ;
  https://qpost.dev/guides/publishing-api-access/ ;
  https://www.breakreach.com/developers/tiktok-api ;
  https://www.tryadeli.com/blog/how-to-get-tiktok-api-access ;
  https://postqued.com/blog/tiktok-official-api

### What credentials the system will need

| Credential | Where it goes |
|---|---|
| `TIKTOK_CLIENT_ID` / `TIKTOK_CLIENT_SECRET` (TikTok for Developers app) | Postiz sidecar `.env` |
| `TIKTOK_BUSINESS_CLIENT_ID` / `TIKTOK_BUSINESS_CLIENT_SECRET` | Only if the Business/Accounts API path is chosen instead — not the default |
| Creator account, connected via OAuth | Postiz dashboard (Channels) — after app review + audit |
| `POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY` | Main repo `.env` (unchanged) |

### What is already wired today

- Postiz supports TikTok video + photo posts via the Content Posting API
  (Direct Post and upload-to-inbox); our backend client is
  platform-agnostic.
- Caption / short-video formats for TikTok are the most-studied in the
  playbook (Videlyze hook data, loop design, "no captions" as a first-class
  output).

### What is NOT ready yet

- No TikTok developer app, no app review submission, no audit — so today
  any TikTok post would be private-only even if connected.
- No TikTok account connected in Postiz.
- Postiz's TikTok integration has no native future-scheduling endpoint in
  the public Content Posting API (per Postqued, Oct 2026) — scheduled
  TikTok posts depend on Postiz/Temporal holding the post and publishing
  at the due time, which is untested here.
- Direct Post daily cap is account-dependent (typically ~15 posts/day,
  shared across apps) — confirm at connect time.

## X

### What the developer app needs

- An X account + a developer app created at **console.x.com**: accept the
  Developer Agreement, complete a short developer profile (how the API
  will be used — the use-case description is binding), create the app, and
  enable OAuth 2.0 (PKCE for user context) for posting as an account.
- Credentials issued on creation: API Key + Secret, Bearer token, Access
  Token + Secret. They are shown once — store them immediately.

### Review / approval and realistic timelines

- **No human review / approval queue for standard access** (as documented
  Nov 2026): credentials work once created. Approval is needed only for
  Enterprise volume (above the 3M post-read monthly cap) or special access
  such as the Ads API, via X sales forms — X publishes no timeline for
  those.
- Realistic time to working credentials: **~30 minutes**. The gate is
  money and policy, not review: the API is **pay-per-use only since
  February 2026** — the old Free / Basic ($200/mo) / Pro ($5,000/mo)
  subscriptions were closed to new signups, so older guides quoting those
  tiers are outdated. As of Nov 2026 reports: post read $0.005, user read
  $0.010, post create $0.015, post create with a URL $0.20, from prepaid
  credits; no free tier for new developers. **Re-verify pricing at
  docs.x.com at decision time** — this changed once already in 2026 and
  the $20-after-first-purchase credit term also changed in Oct 2026.
- Policy notes: the Developer Agreement (Apr 27, 2026) forbids using X
  content to train foundation/frontier models; automated posting must
  comply with X's automation rules, and X may enforce against a use case
  after the fact.
- Sources: https://scrapeio.com/blog/how-to-get-an-x-api-key ;
  https://scrapeio.com/blog/is-the-x-twitter-api-free ;
  https://www.twitterapis.com/blogs/how-to-get-twitter-api-key ;
  https://oauthseus.vercel.app/guides/x (pricing as of 2026-10-30) ;
  older tier pricing (now superseded for new signups) — https://elfsight.com/blog/how-to-get-x-twitter-api-key-in-2026/

### What credentials the system will need

| Credential | Where it goes |
|---|---|
| `X_API_KEY` / `X_API_SECRET` (Postiz's names for the X app key/secret) | Postiz sidecar `.env` |
| X account OAuth tokens (Access Token + Secret) | Postiz dashboard (Channels) — OAuth flow at connect time |
| Prepaid pay-per-use credits + a spending limit | X Developer Portal (billing) — set the limit before the first run |
| `POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY` | Main repo `.env` (unchanged) |

### What is already wired today

- Postiz supports X posting; our backend client is platform-agnostic.
- Playbook evidence for X exists (reply-weighted ranking, threads,
  screenshot-reposts) — content-side, not integration-side.

### What is NOT ready yet

- No X developer app, no credits purchased, no spending limit set, no
  account connected in Postiz.
- No cost model for our posting volume: at $0.015/post (plain) the post
  itself is cheap, but reads (analytics/replies, $0.005/post read) and
  URL posts ($0.20 each) add up — budget before enabling, and note the
  3M post-read monthly cap before Enterprise is required.
- X is policy-blocked for anonymous fetching in this environment
  (playbook §0) — that affects research scraping only, not the official API.

## YouTube

### What the developer app needs

- A **Google Cloud project** with the **YouTube Data API v3** enabled and
  an **OAuth 2.0 client** (web application type). Exactly one Cloud project
  per API client. A homepage on a verified domain + public privacy policy
  are required for verification.
- OAuth scopes for uploading/managing a channel's videos are **sensitive
  scopes** (`youtube.upload` and friends) — they trigger Google OAuth
  verification for any public launch, with a demo video of the OAuth flow
  and a justification per scope.

### Review / approval and realistic timelines

- **Two separate reviews.** (1) **Google OAuth verification**: estimates
  differ by source — about **3–5 business days** for sensitive scopes per
  some provider docs, about **10 business days** per others (Breakreach,
  Oct 2026); restricted scopes run ~6 weeks. Treat 10 business days as
  the planning figure and re-verify at submission.
- (2) **YouTube API compliance audit** (Audit and Quota Extension Form):
  required for extra quota AND — for projects created after July 28,
  2020 — before uploads can be anything but **private**. YouTube
  publishes **no timeline** ("a member of YouTube's API Services team
  will contact you as soon as possible"). Third-party reports put it at
  **several weeks to several months**, often with follow-up questions.
  A failed audit can be appealed via the Appeals Form; an audit within
  the last 12 months can be reused for a further extension.
- Default quota (no audit): **10,000 units/day** for most endpoints,
  plus **100 `search.list`** and **100 `videos.insert`** calls/day
  (uploads in their own bucket since June 2026). Every request costs at
  least 1 unit, even an invalid one.
- Sources: YouTube quota/compliance audits (official) — https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits ;
  https://www.breakreach.com/developers/youtube-api ;
  https://verapli.com/guides/youtube/oauth-verification-scopes ;
  https://verapli.com/guides/google/youtube-data-api

### What credentials the system will need

| Credential | Where it goes |
|---|---|
| `YOUTUBE_CLIENT_ID` / `YOUTUBE_CLIENT_SECRET` (Google OAuth client) | Postiz sidecar `.env` |
| Channel account, connected via OAuth | Postiz dashboard (Channels) — after OAuth verification |
| `POSTIZ_ENABLED` / `POSTIZ_BASE_URL` / `POSTIZ_API_KEY` | Main repo `.env` (unchanged) |

### What is already wired today

- Postiz supports YouTube uploads; our backend client is platform-agnostic.
- Long-form / faceless-YouTube content patterns are the best-documented
  in the playbook, and the learning-loop pacing seeds already carry
  per-niche YouTube parameters (documentary/history/what-if) — but those
  are content parameters, not a YouTube connection.

### What is NOT ready yet

- No Google Cloud project, no OAuth client, no OAuth verification, no
  compliance audit — so today any YouTube upload via a new project would
  stay **private** until the audit passes.
- No YouTube channel connected in Postiz.
- No quota plan: 100 uploads/day default is ample for this system, but
  the audit — not quota — is the gating item, and its timeline is the
  least predictable of the four platforms.
- YouTube's July 2025 "inauthentic content" policy (playbook §1.10) means
  mass-produced interchangeable uploads risk demonetisation/limits — the
  judge's swap-the-noun test is the backstop, and it must stay in the
  publish path for YouTube.

## What is NOT ready for any platform yet (shared)

- Postiz is not deployed (package ready: `postiz/`; no host chosen).
- No developer app created on any platform; no account connected; no API
  key issued.
- No niche + example posts in the influencer's own voice, no first-platform
  choice, no warm-vs-bold default (P3 §5 open items — unchanged).
- No per-platform publish test has been run through our backend; the
  Postiz payload shape per provider is validated server-side and must be
  confirmed against the running instance's Swagger docs before coding a
  new provider against it (POSTIZ.md caveat).
- The approval gate stays admin-toggleable, default autonomous; the
  learning loop ranks only and never publishes — none of that changes
  when a platform is added.

## Sources (all accessed 2026-11-29)

- Meta App Review timing: https://www.tryadeli.com/blog/meta-app-review-time
- Meta App Review timing: https://bundle.social/blog/meta-app-review-20-days
- Instagram API pricing / review: https://schedpilot.com/instagram-api-pricing/?lang=en
- Instagram App Review case study: https://www.mellow.world/hub/blog/instagram-messaging-app-review
- Instagram API guide: https://postproxy.dev/blog/post-to-instagram-via-api/
- TikTok App Review FAQ (official): https://developers.tiktok.com/docs/en/getting-started-faq
- TikTok publishing access: https://qpost.dev/guides/publishing-api-access/
- TikTok API 2026: https://www.breakreach.com/developers/tiktok-api
- TikTok API access guide: https://www.tryadeli.com/blog/how-to-get-tiktok-api-access
- TikTok official API: https://postqued.com/blog/tiktok-official-api
- X API key guide: https://scrapeio.com/blog/how-to-get-an-x-api-key
- X API pricing / approval: https://scrapeio.com/blog/is-the-x-twitter-api-free
- X API key (Nov 2026 recheck): https://www.twitterapis.com/blogs/how-to-get-twitter-api-key
- X OAuth / pay-per-use: https://oauthseus.vercel.app/guides/x
- X API guide (older tier pricing, superseded for new signups): https://elfsight.com/blog/how-to-get-x-twitter-api-key-in-2026/
- YouTube quota / compliance audits (official): https://developers.google.com/youtube/v3/guides/quota_and_compliance_audits
- YouTube API 2026: https://www.breakreach.com/developers/youtube-api
- YouTube OAuth verification: https://verapli.com/guides/youtube/oauth-verification-scopes
- YouTube Data API setup: https://verapli.com/guides/google/youtube-data-api
