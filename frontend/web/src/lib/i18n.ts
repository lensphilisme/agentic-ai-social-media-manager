/**
 * Wave 47: UI language (English / Español / Kreyòl ayisyen).
 *
 * Scope is the app chrome a person touches on every screen — sidebar,
 * mobile nav, quick actions, common buttons and status words.
 * Wave 55 extends it to
 * GlobalSearch, HelpCenter chrome, NotificationBell, login, and the
 * dashboard/studio headers+actions. Deeper page bodies (help topic
 * text, Manual/AI studio flows, notification title/body from the
 * backend) stay English for now and fall back cleanly; nothing
 * renders a raw key. ES/HT here is chrome-grade, not native-reviewed.
 *
 * Wave 80: deep page bodies (studio Manual/AI, comments, calendar,
 * agents, notifications centre) translate via lib/i18n-deep.ts —
 * English stays inline at those call sites so this sync dictionary
 * does not grow; ES/HT deep strings ride the same lazy packs.
 *
 * Wave 62: ES/HT dictionaries live in lib/i18n-es.ts / i18n-ht.ts
 * and load as lazy chunks; only English is synchronous (see
 * loadLocale; Wave 62 also dropped 14 dictionary keys no surface
 * referenced — dead strings ship in every route's sync chunk).
 * The choice is remembered on this device only
 * (localStorage), like
 * nav-prefs. It does NOT change caption language: that is per agent /
 * per Page (PageLanguageSelect) and stays independent on purpose —
 * reading the UI in Kreyòl while posting in English is a real setup.
 */
import {
  breadcrumbsForPath,
  navigation,
  quickActions,
  titleForPath,
  type Crumb,
  type NavItem,
} from "@/components/navigation";

export const LOCALES = ["en", "es", "ht"] as const;
export type Locale = (typeof LOCALES)[number];

export const LOCALE_NAMES: Record<Locale, string> = {
  en: "English",
  es: "Español",
  ht: "Kreyòl ayisyen",
};

/** Short label for the segmented toggle. */
export const LOCALE_SHORT: Record<Locale, string> = { en: "EN", es: "ES", ht: "HT" };

export const LOCALE_STORAGE_KEY = "agentic:ui-locale";
export const LOCALE_EVENT = "agentic:ui-locale-change";

export function isLocale(value: unknown): value is Locale {
  return value === "en" || value === "es" || value === "ht";
}

/** Best guess from the browser's language list; English otherwise. */
export function detectLocale(languages?: readonly string[]): Locale {
  for (const lang of languages ?? []) {
    const base = lang.toLowerCase().split("-")[0];
    if (isLocale(base)) return base;
  }
  return "en";
}

export function getStoredLocale(): Locale {
  try {
    const raw = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    if (isLocale(raw)) return raw;
  } catch {
    /* private mode — fall through to browser language */
  }
  return detectLocale(window.navigator.languages);
}

export function setStoredLocale(locale: Locale) {
  // Fetch the pack in parallel with the re-render; English shows
  // for the (usually cached, sub-second) gap, then LOCALE_EVENT
  // re-renders in the chosen language when it lands.
  void loadLocale(locale);
  try {
    window.localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    /* preference just won't persist */
  }
  document.documentElement.lang = locale;
  window.dispatchEvent(new Event(LOCALE_EVENT));
}

const en = {
  tagline: "Content, schedules, comments, and growth.",
  jumpTo: "Jump to…",
  pinned: "Pinned",
  recent: "Recent",
  mainNav: "Main navigation",
  mobileNav: "Mobile navigation",
  navigate: "Navigate",
  allDestinations: "All destinations",
  quickActions: "Quick actions",
  create: "Create",
  close: "Close",
  closeCreateMenu: "Close create menu",
  closeNavigation: "Close navigation",
  pin: "Pin {label} to the top",
  unpin: "Unpin {label}",
  pinTitle: "Pin to top",
  unpinTitle: "Unpin",
  shortcutsHint: "Press ? for keyboard shortcuts (g then a letter). Star a row to pin it.",
  language: "Language",
  uiLanguage: "App language",
  uiLanguageHelp: "Changes the menus and buttons. It does not change the language your posts are written in.",
  search: "Search",
  save: "Save",
  cancel: "Cancel",
  delete: "Delete",
  next: "Next",
  yes: "Yes",
  no: "No",
  loading: "Loading…",
  paused: "Paused",
  running: "Running",
  draft: "Draft",
  scheduled: "Scheduled",
  published: "Published",
  failed: "Failed",
  more: "More",
  searchEverything: "Search everything",
  breadcrumb: "Breadcrumb",
  signOut: "Sign out",
  signingOut: "Signing out…",
  searchEverythingAria: "Search everything (Control or Command K)",
  searchDialogTitle: "Search agents, Pages, posts, topics, templates and comments, or jump to a page",
  searchPlaceholder: "Search, or jump to a page or action…",
  searchHint: "Quick actions, pinned and recent first. ↑↓ to move, Enter to open, Esc to close.",
  searching: "Searching…",
  searchResultCount: "{count} results",
  searchNoMatch: "Nothing found for “{query}”.",
  goTo: "Go to",
  searchResults: "Search results",
  searchFailed: "Search failed. Try again.",
  posts: "Posts",
  help: "Help",
  helpIntro: "Search plain answers — held posts, Instagram retries, daily limits, shortcuts. Press ? any time.",
  helpSearch: "Search help",
  helpSearchPlaceholder: "Try: instagram failed, clone, daily limit, undo…",
  helpCategories: "Help categories",
  catAll: "All",
  catStart: "Start",
  catRun: "Run",
  catFix: "Fix a problem",
  catAccount: "Account",
  allHelp: "All help",
  open: "Open",
  helpTopics: "Help topics",
  helpNoMatch: "No help matches “{query}”.",
  helpNoMatchHint: "Try one word, or clear the search to browse all {count} topics.",
  helpShowing: "Showing help topic: {title}",
  helpTopicCount: "{count} help topics",
  helpHighlighted: "Highlighted: {title}. Press Enter to open.",
  shortcutsTitle: "Keyboard shortcuts (g + letter)",
  shortcutsIntro: "Press g, then a letter. Shortcuts pause while you type. Ctrl/⌘ K or / = search, ? = this help. Comments/approvals: j k move · a approve · i ignore · x select · Shift+A all.",
  pressKeys: "Press {keys}",
  createPostManual: "Create a post (Manual Studio)",
  teamInvites: "Team & invites",
  notifications: "Notifications",
  notificationsUnread: "Notifications, {count} unread",
  unreadSuffix: "{count} unread",
  markAllRead: "Mark all read",
  markRead: "Mark read",
  markReadAria: "Mark read without opening: {title}",
  loadingNotifications: "Loading notifications…",
  notificationsEmpty: "Nothing yet. Publish results, Instagram cross-post problems, comments needing a reply, daily-limit warnings and connection problems will appear here.",
  viewAllNotifications: "View all notifications",
  unreadSr: "(unread)",
  couldNotLoadNotifications: "Could not load notifications.",
  couldNotMarkRead: "Could not mark that read.",
  couldNotMarkAllRead: "Could not mark notifications read.",
  kindPublishProblem: "Publishing problem",
  kindInstagramCrossPost: "Instagram cross-post",
  kindComment: "Comment",
  kindDailyLimit: "Daily limit",
  kindConnection: "Connection",
  openComments: "Open comments",
  reconnectPage: "Reconnect Page",
  seeLimits: "See limits",
  openCalendar: "Open calendar",
  openActivity: "Open activity",
  openPost: "Open post",
  openAgents: "Open agents",
  skipToSignIn: "Skip to sign-in form",
  signIn: "Sign in",
  email: "Email",
  password: "Password",
  authCode: "Authenticator or recovery code (if enabled)",
  signingIn: "Signing in…",
  signInFailed: "Sign-in failed. Check your credentials and authenticator code, or try again shortly.",
  loginHelp: "Accounts are created by your workspace admin — there is no public sign-up. New here? Ask your admin for your sign-in details or an invite link. Forgot your password? Your admin can reset it.",
  legalNav: "Legal",
  privacyPolicy: "Privacy Policy",
  termsOfService: "Terms of Service",
  dataDeletion: "Data Deletion",
  createPost: "Create a post",
  generateWithAi: "Generate with AI",
  refreshAnalytics: "Refresh analytics",
  runSchedulerNow: "Run scheduler now",
  runAllAgents: "Run all agents",
  connectPageFirst: "Connect a Page first",
  createAgentFirst: "Create an agent first",
  dashboardLoadError: "Dashboard data could not be loaded. Check your connection and refresh — until then, treat the numbers below as unknown, not zero.",
  keyNumbers: "Key numbers",
  totalPagesConnected: "Total pages connected",
  pagesNote: "Facebook first, more platforms soon",
  activeAgents: "Active agents",
  activeAgentsNote: "“Run all agents” starts every active agent right away",
  approvalsPending: "Approvals pending",
  approvedScheduled: "{count} approved scheduled",
  topicsAvailable: "Topics available",
  sourcesConnected: "{count} sources connected",
  pageFollowers: "Page followers",
  pageLikes: "Page likes",
  connectPageGrowth: "Connect a Facebook Page to start tracking follower growth here.",
  connectPage: "Connect a Page",
  howItRuns: "How it runs",
  howSchedulerBody: "prepares upcoming posts and publishes each one when its time comes.",
  howCommentsBody: "new comments are collected and sorted every 2 minutes, and answered when auto-reply is on.",
  howEngagementBody: "likes and pins that help good comments get seen.",
  howRunsNote: "No follower numbers yet? Connect a Facebook Page, publish a few posts, then refresh the numbers.",
  openCard: "Open →",
  openCardAria: "{label}: {value}. Open.",
  submitting: "Submitting…",
  actionCompleted: "Completed. Dashboard refreshed.",
  actionStarted: "Started. Check Activity for progress.",
  actionFailed: "That could not be started. Try again.",
  contentStudio: "Content Studio",
  studioSections: "Studio sections",
  tabSaved: "Saved",
  tabManual: "Manual Studio",
  tabAi: "AI Studio",
  createNewContent: "Create new content",
} as const;

export type MessageKey = keyof typeof en;

export type NavCopy = { label: string; hint: string };

/** One lazy language pack (lib/i18n-es.ts / lib/i18n-ht.ts). */
export type LocaleBundle = {
  messages: Record<MessageKey, string>;
  /** Wave 80 deep-body strings, keyed by the td() call-site key. */
  deep: Record<string, string>;
  nav: Record<string, NavCopy>;
  group: Record<string, string>;
  quick: Record<string, NavCopy>;
};

/**
 * Wave 62: only English ships in the synchronous chunk. ES/HT packs
 * are dynamic-import chunks (~7kB gzip together) that used to ride
 * every panel route and pushed 14 routes over the sync-JS budget.
 * A pack loads when its language is picked, and at startup when it
 * is the stored language (see the kick-off at the bottom of this
 * module + useLocale), so a returning ES/HT reader's pack is in
 * flight before hydration finishes. Until a pack arrives, chrome
 * falls back to English — never a raw key, never a blank — and the
 * arrival re-renders every useLocale surface via LOCALE_EVENT.
 */
/** Loaded ES/HT packs (lib/i18n-deep.ts reads .deep from here). */
export const bundles: Partial<Record<Locale, LocaleBundle>> = {};
const pendingBundles: Partial<Record<Locale, Promise<void>>> = {};

/** Load a language pack once; safe to call repeatedly. A failed
 *  chunk fetch (offline first visit) leaves English in place and
 *  clears the pending slot so a later call can retry. */
export function loadLocale(locale: Locale): Promise<void> {
  if (locale === "en" || bundles[locale]) return Promise.resolve();
  pendingBundles[locale] ??= (
    locale === "es" ? import("./i18n-es") : import("./i18n-ht")
  )
    .then((mod) => {
      bundles[locale] = mod.bundle;
      if (typeof window !== "undefined") {
        // useLocale releases the pre-paint hold after the re-render
        // in this language commits — releasing here would paint one
        // English frame between pack arrival and React's update.
        window.dispatchEvent(new Event(LOCALE_EVENT));
      }
    })
    .catch(() => {
      // English fallback stays; clear the slot so a later
      // toggle/mount retries the fetch, and release the pre-paint
      // hold so the fallback is actually visible.
      delete pendingBundles[locale];
      if (typeof window !== "undefined") {
        delete document.documentElement.dataset.localePending;
      }
    });
  return pendingBundles[locale];
}


/** Snapshot for useSyncExternalStore: language + whether its pack
 *  has arrived, so pack arrival alone triggers a re-render even
 *  though the chosen language did not change. */
export function getLocaleSnapshot(): string {
  const locale = getStoredLocale();
  return `${locale}:${locale === "en" || bundles[locale] ? "1" : "0"}`;
}

/** Translate a chrome string; `{name}` placeholders fill from vars.
 *  Falls back to English while the chosen pack is still loading. */
export function t(locale: Locale, key: MessageKey, vars?: Record<string, string>): string {
  let text = bundles[locale]?.messages[key] ?? en[key];
  for (const [name, value] of Object.entries(vars ?? {})) {
    text = text.replaceAll(`{${name}}`, value);
  }
  return text;
}

export function groupLabel(locale: Locale, group: string): string {
  return bundles[locale]?.group[group] ?? group;
}

/** Navigation with labels/hints in the chosen language; hrefs and
 *  English group keys stay stable so filtering/pins never break.
 *  English labels show until the pack arrives. */
export function localizedNavigation(locale: Locale): NavItem[] {
  const copy = bundles[locale]?.nav;
  if (!copy) return navigation;
  return navigation.map((item) => ({ ...item, ...(copy[item.href] ?? {}) }));
}

/** Wave 55: keyed by the action's stable id, NOT its href — hrefs
 *  carry query state (/studio?tab=manual) and must be free to change
 *  without silently dropping ES/HT copy (Wave 53 residual). */
export function localizedQuickActions(locale: Locale) {
  const copy = bundles[locale]?.quick;
  if (!copy) return quickActions;
  return quickActions.map((action) => ({ ...action, ...(copy[action.id] ?? {}) }));
}

/** Document title in the chosen language. Special sub-route titles
 *  (Edit agent…) stay English until their pages are translated. */
export function localizedTitle(locale: Locale, pathname: string): string {
  const item = localizedNavigation(locale).find(
    (n) => pathname === n.href || pathname.startsWith(`${n.href}/`),
  );
  if (!item || locale === "en") return titleForPath(pathname);
  const english = titleForPath(pathname);
  // Only swap when the English title is exactly the nav label, so
  // special titles are never half-translated.
  const englishItem = navigation.find((n) => n.href === item.href);
  return english === `${englishItem?.label} · Agentic Panel`
    ? `${item.label} · Agentic Panel`
    : english;
}

export function localizedBreadcrumbs(locale: Locale, pathname: string): Crumb[] {
  const byHref = new Map(localizedNavigation(locale).map((n) => [n.href, n.label]));
  return breadcrumbsForPath(pathname).map((crumb) =>
    crumb.href && byHref.has(crumb.href) ? { ...crumb, label: byHref.get(crumb.href)! } : crumb,
  );
}

// Returning ES/HT reader: start the pack fetch as soon as any chrome
// module evaluates on the client — before hydration paints the panel
// — instead of waiting for a component effect. Server render stays
// English; useLocale re-renders when the pack lands.
if (typeof window !== "undefined") {
  void loadLocale(getStoredLocale());
}
