/**
 * Wave 23 in-app help content: one searchable source for the Help
 * Center (press `?`), onboarding step help, and error-recovery
 * guidance. Condensed from docs/USER_GUIDE.md + docs/FAQ.md — keep
 * the three in sync when UI behaviour changes. Plain language, no
 * promises the app does not keep (approval OFF by default, quality
 * check always on, Meta-blocked features labelled blocked).
 */
export { openHelp, takePendingHelpTopic } from "./help-open";

export type HelpTopic = {
  id: string;
  title: string;
  category: "Start" | "Create" | "Run" | "Fix a problem" | "Account";
  /** One-line answer shown in results. */
  summary: string;
  /** Numbered/plain steps shown when the topic is opened. */
  steps: string[];
  keywords: string;
  /** Deep link to the screen that does it, when one exists. */
  href?: string;
  hrefLabel?: string;
};

export const HELP_TOPICS: HelpTopic[] = [
  {
    id: "getting-started", title: "Getting started in 10 minutes", category: "Start",
    summary: "Connect a Page, create one agent, make one test post, then switch it on.",
    steps: [
      "Follow the Get started checklist on the Dashboard — it ticks itself off from your real data.",
      "Connect at least one Facebook Page (Pages → Connect).",
      "Create one agent or influencer. A quick-start preset fills mix, frequency and voice in one click; Skip to review jumps past optional steps.",
      "Make one test post in the Studio and look at every slide/frame yourself.",
      "Turn approval ON for the first few days if you want to read drafts before they post (it is OFF by default).",
      "Activate the agent, then check the first real posts on Facebook itself.",
      "Next-step buttons guide each stage (connect → create your first influencer/agent → make your first post → see it on the calendar). A new agent starts paused until you activate it.",
      "Left half-way? The Dashboard shows “Pick up where you left off” with the next step, even if you dismissed the checklist.",
    ],
    keywords: "start begin setup first checklist onboarding new user quickstart",
    href: "/dashboard", hrefLabel: "Open Dashboard checklist",
  },
  {
    id: "connect-page", title: "Connect a Facebook Page (and Instagram)", category: "Start",
    summary: "Use Connect with Facebook; the app never sees your password.",
    steps: [
      "Go to Pages → Connect and read “What you are granting” first.",
      "Sign in on Facebook's own page and pick the Pages you manage.",
      "Instagram must be a professional (business/creator) account linked to that Page — link it in Facebook/Instagram settings first, then reconnect here.",
      "New agents also post to Instagram by default; older agents stay OFF until you turn it on per agent.",
      "If Facebook Login is unavailable to you (Meta App Review), an admin can give you the manual-token route.",
    ],
    keywords: "facebook login connect page instagram link token permission grant meta",
    href: "/pages/connect", hrefLabel: "Connect a Page",
  },
  {
    id: "find-anything", title: "Find anything fast (search, pin, recent)", category: "Start",
    summary: "Ctrl/⌘ K or / searches screens and actions; pin favourites to the sidebar top.",
    steps: [
      "Press Ctrl/⌘ K (or /) anywhere and type — quick actions, pinned and recent screens show before you type.",
      "Star any sidebar row to pin it to the top; Recent remembers where you have been.",
      "The sidebar groups screens as Run / Create / Engage / Plan & grow / System.",
      "On mobile, the bottom bar has Dashboard, Studio, +Create, Comments and More (grouped drawer + search, plus Help and Sign out).",
      "The address bar remembers your view: tabs, filters, search and calendar week/month are in the link, so copying it (or using Back/Forward) returns to the same view. A link to a screen you must sign in for brings you back to that exact view after sign-in.",
      "Press ? for this help, or g then a letter to jump (g s = Studio, g m = Comments).",
    ],
    keywords: "search cmd k ctrl k pin recent navigation sidebar find jump shortcut mobile drawer link url share back forward bookmark deep enlace lyen buscar chèche",
  },
  {
    id: "language", title: "Change the app language (English / Español / Kreyòl)", category: "Start",
    summary: "Use EN / ES / HT at the top (a small menu on phones). Your posts keep their own language.",
    steps: [
      "Tap EN, ES or HT at the top of the screen — on a phone it is the small language menu in the top bar; it is also on the sign-in screen and in Account. The choice is saved on this device.",
      "Menus, buttons and more screens switch language; anything not translated yet (including these help answers) stays in English — nothing breaks. On reload the screen may stay blank for a moment rather than flash the wrong language.",
      "It does not change the language your posts are written in. That is set per agent, and each Page can override it (Pages). If a post clearly comes out in the wrong language for its agent/Page, the quality check holds it and says so.",
      "Guías en español y rezime an kreyòl: docs/USER_GUIDE_ES_HT.md in the project files.",
    ],
    keywords: "language idioma lang español espanol spanish kreyol kreyòl creole haitian english traducir tradwi",
  },
  {
    id: "clone-agent", title: "Clone an agent or influencer", category: "Create",
    summary: "One click copies every setting into a new copy that starts paused.",
    steps: [
      "On the Agents or Influencers list, click Clone on the row you want to copy.",
      "The copy keeps Pages, persona/voice, templates, caption styles, watermark, guardrails, topic sources and keywords.",
      "It does NOT copy posts or history, and it starts paused — nothing posts twice.",
      "Rename it, tweak what should differ, then activate it when ready.",
    ],
    keywords: "clone copy duplicate variant same settings paused copy 2",
    href: "/agents", hrefLabel: "Open Agents",
  },
  {
    id: "presets-skip", title: "Quick-start presets and Skip to review", category: "Create",
    summary: "Create in 2–3 clicks: pick a preset, skip optional steps, create.",
    steps: [
      "Agent wizard presets (Balanced / Viral / Educational / News / Community) set content mix, frequency and voice in one click.",
      "Skip to review works from any step once name + Page are set — later steps have safe defaults you can edit any time.",
      "Influencer wizard: first Page is pre-selected; frequency chips and Select all / Primary only speed up Page picking.",
      "Nothing is locked in: every choice stays editable in the agent/influencer editor.",
    ],
    keywords: "preset wizard skip review fast create balanced viral defaults steps",
    href: "/agents/new", hrefLabel: "New agent",
  },
  {
    id: "templates", title: "Templates: quote, carousel, video, motion, story", category: "Create",
    summary: "About 54 designs; every slide/frame must carry real content or it is blocked.",
    steps: [
      "Quote/image (~28), Carousel (3), Video (6), Motion (12), Story (5) — pick favourites per agent or let it use the full set that fits the channel.",
      "Carousel: every slide needs real body text, not just a title. Paste many ideas at once (“Heading | body” per line) and duplicate slides in the editor.",
      "Video/motion must have a real visual layer — captions alone are blocked. Some motion templates need your uploaded photos/product shots and only run on their own when their media pool has files.",
      "Preview the exact result and check every slide/frame before posting.",
    ],
    keywords: "template quote carousel video motion story picker slides design what-if",
    href: "/templates", hrefLabel: "Open Templates",
  },
  {
    id: "studio-fast", title: "Studio shortcuts (quick save, schedule chips)", category: "Create",
    summary: "Typed posts can save/schedule/publish without walking every step.",
    steps: [
      "Write step: quick Save / Schedule / Publish, Ctrl/⌘+Enter publishes, character count is live.",
      "Schedule chips: in 1 hour, today 6pm, tomorrow 9am, next Monday 9am (your account time zone), plus exact time and Clear.",
      "Drafts autosave as you type — after a refresh, Restore brings your words back.",
      "Uploads are capped at 16 MB per file; a bigger file is refused with a clear message.",
    ],
    keywords: "studio create post draft autosave schedule chips publish ctrl enter upload",
    href: "/studio", hrefLabel: "Open Studio",
  },
  {
    id: "forms-undo", title: "Forms: autosave, undo delete, searchable pickers", category: "Create",
    summary: "Drafts restore after refresh; deletes wait 8 seconds so Undo can cancel them.",
    steps: [
      "Long forms (agent/influencer editors and the create-agent wizard, Studio, Topics) autosave a draft on this device; a banner offers Restore after a refresh or after signing in again. Saving clears the draft. Short secret forms (Page tokens) are never autosaved, on purpose.",
      "Deleting topics, ideas, series, caption presets, media-pool items and similar shows an Undo toast — the delete only commits when the toast expires.",
      "Long dropdowns (agents, Pages, time zones) are type-to-filter: type, ↑↓, Enter. Esc clears filters/search boxes.",
      "Date filters have one-click presets (Today / Yesterday / 7d / 30d / All); tables sort by column and remember page size.",
      "Security actions (revoke API key, delete webhook, remove team member) ask to confirm instead of undo, so they stop working immediately.",
    ],
    keywords: "autosave draft restore undo delete toast form select timezone sort table pagination confirm",
  },
  {
    id: "approval-quality", title: "Approval vs the quality check", category: "Run",
    summary: "Approval is OFF by default (agents post alone); the quality check always runs.",
    steps: [
      "By default agents publish on their own after the quality check passes — no person approves unless you or an admin turned approval ON.",
      "The quality check (self-judge) cannot be turned off. It holds title-only carousel slides, caption-only videos, unreadable captions, near-duplicates and posts clearly written in the wrong language for the agent/Page, and says why.",
      "A held post is not deleted — open it, read the reason, fix the words/visual, retry.",
      "Approve waiting drafts in bulk from the approvals view (Shift-click ranges; j/k move, x select, Shift+A all).",
    ],
    keywords: "approval autonomous quality judge held blocked self-judge publish alone review",
    href: "/scheduler", hrefLabel: "Open Scheduler",
  },
  {
    id: "comments-triage", title: "Sort comments fast with the keyboard", category: "Run",
    summary: "j/k move, a approve and send, i ignore, s suggest a reply, x select. Filters are remembered.",
    steps: [
      "In Comments: j/k move between cards, a approves and sends (confirm kept), i ignores, s suggests, x selects, Shift+A selects all.",
      "Inside a reply draft: Ctrl/⌘+Enter sends, Ctrl/⌘+S saves.",
      "Status/category/sentiment/sort filters are remembered between visits; Clear filters resets them.",
      "Auto-reply is OFF by default and needs both the agent switch and your rules; every auto-reply is quality-checked, hourly-capped and logged.",
    ],
    keywords: "comments reply triage keyboard auto-reply suggest approve ignore spam",
    href: "/comments", hrefLabel: "Open Comments",
  },
  {
    id: "calendar-bulk", title: "Calendar: drag, bulk move, series, evergreen", category: "Run",
    summary: "Ctrl/Shift-click posts to move them ±1/±7 days in one action.",
    steps: [
      "Drag a post to a new time, or Ctrl/⌘/Shift-click several movable posts and use Move −7/−1/+1/+7d — one request, per-post results, approval state preserved.",
      "Times use your account time zone; clashes (posts too close) are warned, not silently moved.",
      "Series plans part 1, 2, 3 spaced out; empty parts are never scheduled.",
      "Evergreen recycles your best posts on a cycle (g c).",
    ],
    keywords: "calendar scheduler bulk move drag series evergreen recycle timezone clash",
    href: "/scheduler", hrefLabel: "Open the calendar",
  },
  {
    id: "analytics-honest", title: "Analytics: “not measured yet” is not zero", category: "Run",
    summary: "Unmeasured numbers are labelled, never shown as 0 or invented.",
    steps: [
      "If Meta has not returned numbers yet, the app says “not measured yet” and leaves the post out of averages.",
      "Instagram reach/saves stay unmeasured until Meta approves the insights permission.",
      "Best-time-to-post says “not enough data” until enough measured posts exist.",
      "Stale numbers are labelled with when they were measured — wait for the next refresh.",
    ],
    keywords: "analytics numbers impressions reach not measured zero growth best time",
    href: "/analytics", hrefLabel: "Open Analytics",
  },
  {
    id: "post-held", title: "My post was held / did not publish", category: "Fix a problem",
    summary: "Open the post and read the reason — held is not deleted.",
    steps: [
      "Quality check failed: fix the named problem (add slide body text, real visual, readable captions, less duplicate text) and retry.",
      "Approval ON: the draft is waiting for a person — approve it in the approvals view.",
      "Daily limit used up: making new content pauses until midnight in your time zone; already-scheduled posts can still publish. Text and image limits are separate — if only the image limit is used up, motion/render posts wait but text posts can still be made.",
      "Wrong language: the words clearly do not match the agent/Page language — fix the words or the agent/Page language setting, then retry.",
      "Page token problem: reconnect the Page (Pages) — agent and settings stay. A scheduled post caught by a dead token is kept waiting (not lost) and publishes once after you reconnect; do not create a duplicate.",
      "Agent paused: resume it. Delivery uncertain: check Facebook itself before retrying so you do not post twice.",
    ],
    keywords: "held not published failed stuck reason quality quota token paused retry",
    href: "/activity", hrefLabel: "Open Activity",
  },
  {
    id: "instagram-failed", title: "Facebook posted, Instagram did not", category: "Fix a problem",
    summary: "Check Instagram first, then Retry Instagram — Facebook is never re-sent.",
    steps: [
      "Open the post and read the Instagram error (often 2207076, media download failed).",
      "Check Instagram itself: if the post landed, do NOT retry.",
      "If it is missing, use Retry Instagram on the post — it retries Instagram only, no duplicate Facebook post.",
      "Still failing: confirm Instagram is professional + linked to the Page, reconnect the Page, or re-render the video.",
    ],
    keywords: "instagram failed crosspost retry 2207076 duplicate facebook posted",
    href: "/notifications", hrefLabel: "Open Notifications",
  },
  {
    id: "page-token", title: "Page stopped working / reconnect it", category: "Fix a problem",
    summary: "Reconnecting gives the app a fresh key (token) from Facebook. Your agent, drafts and settings stay.",
    steps: [
      "Go to Pages and reconnect (Facebook Login again, or manual token if that is how you connected).",
      "Tokens expire, and Facebook revokes access on password change, app removal, or losing your Page role.",
      "Make sure you still manage the Page and Instagram is still linked if you cross-post.",
      "Disconnect is different: it deletes the stored token immediately and stops posting; published posts stay on Facebook.",
    ],
    keywords: "token expired reconnect disconnect page warning revoked permission",
    href: "/pages", hrefLabel: "Open Pages",
  },
  {
    id: "slow-generation", title: "Everything is slow / generation takes minutes", category: "Fix a problem",
    summary: "First wake-up can take up to a minute — the free server sleeps when idle.",
    steps: [
      "Slow once, then fine: the free server was asleep. A “Waking the server up” banner counts the seconds (also on the sign-in screen) — keep the page open, wait, and do not re-submit, so you do not create duplicates.",
      "Muse gateway generation queues (seconds to minutes) and suits scheduled posts. For instant work, add a free Gemini or Groq key in Account → AI.",
      "If a render is interrupted by a server restart it is marked interrupted, quota is refunded, and you can resume/re-run.",
      "A page that fails to load offers Try again in place; if you went offline it retries by itself when the connection returns.",
    ],
    keywords: "slow loading wake waking sleep cold start gateway queue minutes timeout offline retry error page lento despierta dòmi reveye",
    href: "/account?tab=ai", hrefLabel: "AI settings",
  },
  {
    id: "lost-work", title: "I lost my draft / deleted something by mistake", category: "Fix a problem",
    summary: "Check the restore banner and the Undo toast before retyping.",
    steps: [
      "Refreshed mid-form: reopen the same form — an autosaved-draft banner offers Restore (same device/browser).",
      "Just deleted: click Undo on the toast within ~8 seconds; after it expires the delete has committed.",
      "Held/failed posts are kept with their reason — check Activity and the post itself before recreating.",
      "Workspace export (Account) is your own backup; it never contains Page tokens or AI keys.",
    ],
    keywords: "lost draft deleted mistake undo restore refresh recover backup export",
    href: "/account", hrefLabel: "Open Account",
  },
  {
    id: "quota-ai-keys", title: "Daily limits and AI keys (free first)", category: "Account",
    summary: "Defaults 100 text + 25 image/day; free Gemini/Groq keys beat the queue.",
    steps: [
      "Text (100/day) and image (25/day) limits are separate and reset at midnight in your time zone; attempts count, server-restart interruptions are refunded. Only an admin can raise limits.",
      "If only the image limit is used up, motion/render work waits for the reset while text work can continue; if the text limit is used up, new making pauses (already-scheduled posts can still publish). Caption transcription/burn-in counts toward the text limit.",
      "Account → AI: server default, Muse gateway (no key, queued), Gemini/Groq free keys (fast), or OpenAI/Anthropic (may bill you).",
      "Keys are stored encrypted, shown masked, used only for your account, never sent to another provider.",
      "Free providers have their own daily limits — you can hit theirs before this app's quota.",
    ],
    keywords: "quota limit daily ai key gemini groq openai anthropic gateway cost free",
    href: "/account?tab=ai", hrefLabel: "AI settings",
  },
  {
    id: "notifications", title: "Notifications: filter and mark read by kind", category: "Run",
    summary: "Filter by kind, mark that kind read, tap through to the post/Page.",
    steps: [
      "The bell and Notifications page cover published/failed posts, Instagram failures, comments needing replies, token problems and quota warnings.",
      "Kind chips filter the list; Mark read applies to the filtered kind only.",
      "Unread-only is remembered. Tap a notification to open the thing it is about.",
    ],
    keywords: "notifications bell unread filter mark read alerts quota token",
    href: "/notifications", hrefLabel: "Open Notifications",
  },
  {
    id: "backup-delete", title: "Backup, restore and deleting your data", category: "Account",
    summary: "Export never holds tokens/keys; imported agents start paused.",
    steps: [
      "Export your workspace from Account. Media bytes ride along up to 3 MiB; bigger files are listed by fingerprint, not dropped silently.",
      "Restore order: reconnect Pages, re-save AI keys, then import. Imported agents start paused; old scheduled posts return as drafts.",
      "Delete: disconnect a Page (token deleted at once), use the Data Deletion page, or remove the app in Facebook settings.",
      "Posts already on Facebook/Instagram stay there — delete them on those platforms.",
    ],
    keywords: "backup export import restore delete data deletion privacy token",
    href: "/account", hrefLabel: "Open Account",
  },
  {
    id: "meta-review", title: "Why is a feature “blocked” (Meta App Review)?", category: "Account",
    summary: "DMs, IG insights and competitor tracking wait on Meta permission.",
    steps: [
      "Until Meta approves, only app admins/developers/testers can use Facebook Login; others use the manual-token route.",
      "Blocked until approved: keyword DMs, Instagram insights numbers, competitor Page tracking.",
      "The app labels these blocked and sends/reads nothing for them — it does not scrape or invent numbers.",
    ],
    keywords: "meta app review blocked dm insights competitor permission facebook login",
  },
  {
    id: "keyboard", title: "Keyboard shortcuts", category: "Start",
    summary: "g + letter jumps; ? help; Ctrl/⌘ K search; j/k triage.",
    steps: [
      "n creates a post (Manual Studio) from anywhere. g then a letter jumps: g d Dashboard, g s Studio, g m Comments, g l Scheduler, g a Agents, g f Influencers, g n Notifications, g i Ideas, g j Series, g w Growth, g u Account (full list below in this dialog).",
      "Ctrl/⌘ K or / opens search. ? opens this help. Esc closes dialogs.",
      "Comments/approvals: j/k move, x select, a approve, i ignore (comments), Shift+A select all.",
      "Shortcuts pause while you type in a field, and never override browser Ctrl/⌘/Alt shortcuts.",
    ],
    keywords: "keyboard shortcut keys g hotkey accessibility",
  },
  {
    id: "session-expired", title: "“Your session expired” — sign in again", category: "Fix a problem",
    summary: "Sign in again and you return to the exact page; drafts on this device are kept.",
    steps: [
      "This means you were signed out after being away — it is not a mistake in what you typed.",
      "Tap “Sign in again” on the banner. After signing in you come back to the same page and view you were on (a copied link to a signed-in screen works the same way).",
      "Drafts autosaved on this device (agent/influencer forms, create-agent wizard, Studio, Topics) are kept — use the Restore banner to pick up where you left off.",
      "Secret fields (Page tokens, passwords) are never autosaved, so re-enter those. Changing your password signs out your other sessions on purpose.",
    ],
    keywords: "session expired signed out sign in again login timeout banner restore sesion expirada iniciar sesion sesyon ekspire konekte ankò",
    href: "/login", hrefLabel: "Sign in",
  },
  {
    id: "webhooks", title: "Webhooks: tell another tool about posts (admins)", category: "Account",
    summary: "Admins/owner only. Viewers and editors cannot see or change webhooks — ask an admin.",
    steps: [
      "Webhooks live under Notifications. They send a signed message to a web address you control when posts publish/fail or problems happen (for tools like Slack, Discord or Zapier).",
      "Only workspace admins and the owner can see, add, test or delete webhooks. If you are a viewer/editor you will see a note instead of the list — ask a workspace admin; nothing is broken.",
      "The address must start with https://. When you add one, copy the signing secret shown once so your receiver can verify messages really came from here.",
      "Use Send test to check it, and the delivery log (with Retry) to see what was sent. Deleting asks to confirm and stops deliveries at once.",
    ],
    keywords: "webhook webhooks admin owner viewer editor slack discord zapier signing secret delivery test callback notify notificacion webhook admin",
    href: "/notifications", hrefLabel: "Open Notifications",
  },
  {
    id: "captions-burn-in", title: "Captions on video: burn-in, failed, retry", category: "Create",
    summary: "Burned-in captions are part of the video picture. A failed burn keeps the transcript — retry it.",
    steps: [
      "“Burned in” means the caption words are drawn into the video itself, so they show everywhere, even muted and without a caption track.",
      "While it works the job shows as burning — that is progress, not stuck. Only a few caption jobs run at once; extra ones wait or are refused with a clear message, and transcription/burn-in counts toward your daily text limit.",
      "If the burn step fails after the words were transcribed, the transcript is kept: run burn-in again on the same job instead of transcribing from scratch. If it failed before any usable transcript was saved, transcribe again first — the message says which.",
      "A burn interrupted by a server restart is recovered and its daily-limit use refunded; retry when ready. Check the finished video's captions with your own eyes before posting.",
    ],
    keywords: "captions burn in burned subtitle subtitles transcript transcribe video failed retry stuck quemar subtitulos soutit boule",
    href: "/studio", hrefLabel: "Open Studio",
  },
];

/** Ranked multi-term search: every term must hit somewhere; title
 *  hits outrank keyword hits outrank body hits. Empty query = all. */
const fold = (text: string) =>
  text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

export function searchHelp(query: string): HelpTopic[] {
  const terms = fold(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return HELP_TOPICS;
  const scored: { topic: HelpTopic; score: number }[] = [];
  for (const topic of HELP_TOPICS) {
    const title = fold(topic.title);
    const keys = fold(`${topic.keywords} ${topic.category}`);
    const body = fold(`${topic.summary} ${topic.steps.join(" ")}`);
    let score = 0;
    let ok = true;
    for (const term of terms) {
      if (title.includes(term)) score += 4;
      else if (keys.includes(term)) score += 2;
      else if (body.includes(term)) score += 1;
      else { ok = false; break; }
    }
    if (ok) scored.push({ topic, score });
  }
  return scored.sort((a, b) => b.score - a.score).map((s) => s.topic);
}

export function helpTopic(id: string | undefined): HelpTopic | undefined {
  return HELP_TOPICS.find((t) => t.id === id);
}
