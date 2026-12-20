# User Guide — Agentic AI Social Media Manager

This guide is in plain language. Short sentences. No jargon where we can avoid it.

> **One honest note first.** This guide describes the current build of the app.
> If a screen or button named here is not in your app yet, that update has not
> been put live for you yet. Nothing is wrong with your account.

Spanish and Haitian Creole summaries: see [USER_GUIDE_ES_HT.md](USER_GUIDE_ES_HT.md).
Common problems: see [FAQ.md](FAQ.md).

---

## 1. What this app does

This app helps you run Facebook Pages. It can also post to a linked Instagram
account.

You create an **agent** (also called an **influencer**). The agent is like a
helper with its own topic, voice, and style. The agent writes posts. The agent
makes images and videos from templates. The agent can post on a schedule. The
agent can help with comments.

You stay in control. You choose the Pages. You choose the topic. You choose how
often it posts. You can pause an agent at any time.

**Two safety checks you should know about:**

1. **The quality check (self-judge) always runs.** Before a post goes out, the
   app checks it. Weak posts are held back. This check cannot be turned off.
   It blocks things like a carousel slide with only a title, a video with
   captions but no real picture, captions that are too fast to read, and posts
   that are almost the same as a recent post.
2. **Your approval is optional, and it is OFF by default.** By default, agents
   post on their own after the quality check passes. This is called
   "autonomous" mode. If you want to approve every post first, turn approval
   ON for that agent, or ask an admin to turn it on for everyone. Do not assume
   a person approves posts unless you turned this on.

## 2. Getting started

1. Sign in.
2. Follow the **Getting started** checklist on the dashboard, if it shows.
3. Connect at least one Facebook Page (next section).
4. Create your first agent or influencer.
5. Pick its topic, voice, templates, and posting times.
6. Make one test post in the Studio. Look at it with your own eyes.
7. When you are happy, let the agent run. Check the first real posts on
   Facebook itself.

**Tip:** Start with one Page and one agent. Add more later. It is easier to
learn what works.

**Tip:** If you are new, turn approval ON for the first few days. Read the
drafts. Then turn it off when you trust the agent.

## 3. Connect your Facebook Page and Instagram

Go to **Pages → Connect**.

There are two ways to connect:

- **Connect with Facebook** (the normal way). You sign in on Facebook's own
  page. You pick the Pages you manage. The app never sees your Facebook
  password.
- **Manual token** (a backup way). An admin may give you steps for this. Use it
  only if Facebook Login does not work for you.

Before you click, read the **"What you are granting"** panel. It says, in plain
words, what the app can do:

- See the list of Pages you manage, so you can pick one.
- Read your Page's posts, comments, and numbers (likes, shares, and so on).
- Post to your Page for you.
- Reply to comments on your Page, when you allow it.
- Find the Instagram account linked to your Page.
- Post to that Instagram account, when you allow it.

The app does **not** ask for your password. It does not ask for your friends,
your email, or your ads.

### Instagram rules

- Instagram must be a **professional account** (business or creator).
- It must be **linked to your Facebook Page**. Link it in Facebook or
  Instagram settings first. Then connect or reconnect the Page here.
- New agents cross-post to Instagram by default. Older agents stay OFF until
  you turn it on. You can change this per agent at any time.
- Instagram captions have a length limit. If your caption is too long, the app
  shortens it for Instagram and marks that it did so.
- Instagram carousels take 2 to 10 images.

### If a Page stops working

Tokens can expire. Facebook can also remove access. When that happens, the app
shows a warning. Go to **Pages** and **reconnect** the Page. Your agent, drafts,
and settings stay. You do not need to start over.

### Disconnect a Page

Go to **Pages** and disconnect. The stored token is deleted right away. The
agent stops posting to that Page. Posts already on Facebook stay on Facebook.

### A limit you should know (Meta App Review)

Meta must approve this app before people with no role in the app can use
Facebook Login. Until that approval lands, only app admins, developers, and
testers can use Facebook Login. Everyone else can use the manual token flow.
This is Meta's rule, not a bug in your account.

Some features are built but **blocked until Meta approves more permissions**.
The app labels them as blocked. They include:

- Sending a private message (DM) when someone comments a keyword.
- Reading Instagram numbers (reach, saves, and so on).
- Tracking competitor Pages you do not manage.

Nothing is sent or read for those features until Meta grants permission.

## 4. Agents and influencers

An **influencer** is a persona. It has a name, a topic (niche), and a voice.
For example: one influencer for beauty tips, one for news, one for fitness.

An **agent** is the worker that runs it. In daily use, the two words mean
almost the same thing here.

Each agent has:

- **Pages it feeds.** One agent can feed more than one Page. You pick the Pages.
  The same brand can have a Facebook Page and an Instagram account. They are
  channels of the same influencer.
- **Topic and sources.** The agent can follow news feeds (RSS) for its topic.
- **Voice and tone.** Funny, serious, warm, bold — you choose.
- **Posting frequency.** For example, 1, 3, or 6 posts a day. The app spaces
  posts out. It does not dump them all at once.
- **Templates it may use.** See section 5.
- **Comment settings.** See section 8.
- **Approval setting.** On or off. Off is the default. See section 1.

You can **pause** an agent at any time. A paused agent makes no new posts.
Posts already published stay published.

**Health view:** The app shows agent health. If an agent is stuck, paused, or
failing, you can see it there instead of guessing.

## 5. Templates

Templates are ready-made designs. The app puts your words into the design.
Quote cards are always made this way. They are not AI-drawn pictures.

The picker groups templates by family:

- **Quote / image** — text cards and quote pictures (about 28).
- **Carousel** — a set of slides you swipe through: cover, body slides, end
  slide. Every slide must carry real words, not just a title.
- **Video** — short videos with a real visual, words on screen, and voice
  where the template uses voice (about 6).
- **Motion** — animated designs (about 12). Some motion templates need your
  own photos or product pictures. Those only run on their own when you have
  uploaded pictures to their media pool. The picker labels this honestly.
- **Story** — tall designs for Stories (about 5).

You can pick favorite templates for an agent. The agent then chooses from
those. If you pick none, the agent uses the full set that fits the channel.

**Quality rule:** A carousel slide with only a title is blocked. A video with
only captions and no visual is blocked. If a post is held for this reason, the
app says why. Fix the words or the visual, then try again.

## 6. Studio — make a post yourself

The **Studio** is where you make or fix a post by hand.

In the Studio you can:

- Write a post and pick a template.
- Generate words with AI, then edit them.
- Make a quote image, carousel, story, or video.
- Upload your own photo or video (up to 16 MB per upload).
- Add captions to a video and pick a caption style.
- Preview the exact result before you post.
- Post now, schedule it, or save it as a draft.

Always look at the preview. Check every slide. Check the video frames. The
quality check helps, but your eyes are the final check.

**Upload limit:** Files over 16 MB are refused. Make the file smaller and try
again. This limit is real. It is not a bug.

## 7. Calendar and scheduling

The **Calendar** (Scheduler) shows planned posts by month or by week.

- Drag a post to a new time, or tap it to move it.
- The app warns you about clashes (two posts too close together).
- Times use your time zone. Check your time zone in your account settings if
  times look wrong.
- You can select many posts at once to approve, schedule, or delete them.
  Each post still reports its own result. One failure does not hide the rest.

Agents also schedule on their own. They keep a small buffer of future posts
ready, so a slow day does not mean an empty Page. The app can also learn the
best posting times for your Page from real results. If there is not enough
data yet, it says so. It does not guess and call it fact.

**Series:** You can plan a series — part 1, part 2, part 3 — spaced out over
time. Empty parts are never scheduled.

## 8. Comments and auto-reply

The **Comments** center shows comments from your connected Pages.

- Read comments in one place.
- See a suggested reply from the AI.
- Edit the reply, approve it, or write your own.
- Filter by type: positive, question, criticism, spam.
- Work through many comments at once.

### Auto-reply is OFF by default

Nothing replies on its own until you turn it on. This is on purpose.

To use auto-reply, both must be true:

1. Auto-reply is enabled for the agent.
2. You set auto-reply rules for that agent (which comment types may get an
   automatic reply, words to block, and so on).

Even then, each reply must pass the quality check. There is also an hourly
limit. Every automatic reply is logged, so you can see what was sent and why.
If a reply is blocked, the log says why.

**Keyword replies:** You can set a keyword (for example, "GUIDE"). When someone
comments that word, the app can reply with your link. Private-message (DM)
keyword replies are blocked until Meta approves that permission. See section 3.

## 9. Analytics — honest numbers

**Analytics** shows how posts did: likes, comments, shares, views
(impressions), and follower counts. You can drill into one post. You can see
which template types do best. You can get a weekly report.

**The honesty rule:** If a number has not been measured yet, the app says
"not measured yet." It does **not** show zero. Zero would be a lie. Posts that
are not measured yet are left out of averages, not counted as zero.

- **Facebook numbers** come from Meta for your connected Pages.
- **Instagram numbers** (reach, saves, and so on) are "not measured yet" until
  Meta approves the Instagram insights permission. The app will not invent
  them.
- **Best time to post** needs enough measured posts. With too little data, the
  app says "not enough data."
- Follower change is only shown when there are real counts to compare.

If a number looks stale, it is labeled with when it was measured. Wait for the
next refresh instead of trusting an old number as today's number.

## 10. AI settings — free options first

Go to **Account → AI** to choose how words are generated.

Your options:

- **Server default** — use whatever the operator set up. Nothing for you to do.
- **Muse gateway** — no API key needed. Requests queue up and are answered by
  the connected Muse agent. This can take seconds to minutes. It is good for
  scheduled posts. It is slow for instant, click-and-wait work. If the gateway
  is not running, generation waits, then fails honestly. It does not fake a
  result.
- **Gemini (free key)** — Google AI Studio has a free tier. Good default if you
  bring your own key. The app links you to get a key.
- **Groq (free key)** — very fast, free tier, no card required. The app links
  you to get a key.
- **OpenAI** and **Anthropic** — bring your own key. These providers may charge
  you. Check their pricing before you use them.

How keys are handled:

- You paste your key once. It is stored encrypted. It is shown masked after
  that. You can test it, replace it, or clear it.
- Your key is used only for your account. It is never shared with other users.
- A key for one provider is never sent to another provider.
- Free tiers have daily limits. If you hit a limit, generation pauses until it
  resets. That pause comes from the provider, not from this app.

**Voice:** Video narration uses a free voice service by default (edge-tts),
with a fallback chain. If narration fails, the app says so. It does not ship a
silent video and call it narrated.

**Costs in plain words:** The app is built to run on free and cheap services.
Hosting free tiers sleep when idle, so the first action after a quiet spell can
be slow (about 40 seconds). That is the free tier waking up, not your post
failing. If you add a paid AI key, that provider bills you directly.

## 11. Daily limits (quota)

Each account has daily limits for text and image generation. The defaults are
100 text generations and 25 image generations per day. They reset at midnight
in your time zone.

- Attempts count, not only successes. This stops runaway loops.
- If a render crashes because the server restarted, the quota for that job is
  given back.
- Only an admin can raise your limits.
- When you hit a limit, generation stops until reset. Scheduled posts that are
  already made can still publish.

You get a notification before and when you run out. See the next section.

## 12. Notifications

The bell and the **Notifications** page tell you about:

- A post published.
- A post failed to publish.
- Instagram cross-post failed (with the reason, and a link to the post).
- A comment needs a reply.
- A Page token problem (reconnect needed).
- Daily quota almost used up, or used up.

Tap a notification to go to the thing it is about. For an Instagram failure,
use the post's **Retry Instagram** button. It retries Instagram only.
Facebook is never posted twice. Before you retry, check Instagram itself. If
the post is already there, do not retry.

## 13. Backup and restore

There are two different things. Do not mix them up.

1. **Workspace export (you can do this).** In your account, export your
   workspace to a file. It carries your agents, Page references, posts,
   comments, settings, and caption presets. It also carries a media list, with
   the actual files included up to a size cap (3 MiB of media bytes). Bigger
   files are listed by name and fingerprint, not silently dropped.
   - The export **never** contains Page tokens or AI keys.
   - To restore: reconnect your Pages first, re-save your AI keys, then import
     the file. Imported agents start **paused**, so nothing posts by surprise.
   - Old scheduled posts come back as drafts, not as a live queue. Nothing
     re-posts itself after a restore. You reschedule on purpose.
2. **Full database backup (operator job).** Only the operator's database
   backup is complete. If you are the operator, see
   [OPERATOR_RUNBOOK.md](OPERATOR_RUNBOOK.md) and
   [BACKUP_RESTORE.md](BACKUP_RESTORE.md).

**Media storage caps:** Each stored file can be up to 32 MiB. All users
together can store up to 350 MiB. One user can store up to 175 MiB. When a cap
is hit, new uploads are refused with a clear message. Old files are never
deleted behind your back to make room.

## 14. Your data and deletion

- Disconnect a Page: its token is deleted right away.
- Delete your account data: follow the **Data Deletion** page in the app, or
  email the contact shown there. Deletion is done within 30 days of a verified
  request.
- If you remove the app in Facebook settings, Meta can notify the app. The app
  then deletes the Facebook connection data it holds for you: tokens, linked
  Instagram ids, and comments and numbers fetched from Meta. Agents are paused
  and queued posts are cancelled. Pages connected by manual token cannot be
  matched this way until reconnected through Facebook Login. Disconnecting the
  Page covers those.
- Posts already published on Facebook or Instagram stay there. Delete them on
  Facebook or Instagram if you want them gone.
- Content may be AI-generated at your direction. You are responsible for what
  your Pages publish. If your audience or your local rules require an AI
  disclosure, add one to your captions or Page info.

## 15. Troubleshooting (quick)

- **Post held / not published.** Read the reason on the post. Common reasons:
  quality check failed, approval is ON and waiting for you, quota used up,
  Page token expired, or the agent is paused. See [FAQ.md](FAQ.md).
- **Facebook posted, Instagram did not.** Open the post. Read the Instagram
  error. Check Instagram itself first. Then use **Retry Instagram**.
- **Everything is slow once, then fine.** The free server was asleep. First
  wake-up takes about 40 seconds.
- **Generation takes minutes.** The Muse gateway queues work. Use a free
  Gemini or Groq key for faster, instant generation.
- **"Not measured yet" in analytics.** That is honesty, not an error. See
  section 9.
- **Page warning / token issue.** Reconnect the Page in **Pages**.
- **Upload refused.** The file is over 16 MB, or media storage is full. Make
  the file smaller, or delete media you no longer need.
- **Agent not posting.** Check: agent paused? Approval ON with drafts waiting?
  Quota used up? Page disconnected? No templates selected that fit?

More detail: [FAQ.md](FAQ.md). Operators: [OPERATOR_RUNBOOK.md](OPERATOR_RUNBOOK.md).
