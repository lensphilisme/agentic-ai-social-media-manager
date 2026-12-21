export type NavItem = { href: string; label: string; hint: string; group: string };

/** Wave 13A: grouped so the 21 destinations scan as 5 short lists
 *  instead of one flat wall. Order inside a group = task frequency. */
export const navigation: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", hint: "Overview", group: "Run" },
  { href: "/agents", label: "Agents", hint: "Runs your Pages", group: "Run" },
  { href: "/agents/health", label: "Agent health", hint: "Queue", group: "Run" },
  { href: "/influencers", label: "Influencers", hint: "Personas", group: "Run" },
  { href: "/pages", label: "Pages", hint: "FB + IG accounts", group: "Run" },
  { href: "/studio", label: "Studio", hint: "Content", group: "Create" },
  { href: "/templates", label: "Templates", hint: "Quote cards", group: "Create" },
  { href: "/topics", label: "Topics", hint: "Sources", group: "Create" },
  { href: "/inspiration", label: "Inspiration", hint: "Viral bank", group: "Create" },
  { href: "/ideas", label: "Ideas", hint: "Capture", group: "Create" },
  { href: "/series", label: "Series", hint: "Multi-part", group: "Create" },
  { href: "/browser", label: "Browser", hint: "Capture", group: "Create" },
  { href: "/comments", label: "Comments", hint: "Reply inbox", group: "Engage" },
  { href: "/engagement", label: "Engagement", hint: "Outreach", group: "Engage" },
  { href: "/notifications", label: "Notifications", hint: "Inbox", group: "Engage" },
  { href: "/activity", label: "Activity", hint: "Alerts", group: "Engage" },
  { href: "/scheduler", label: "Scheduler", hint: "Calendar", group: "Plan & grow" },
  { href: "/scheduler/evergreen", label: "Evergreen", hint: "Recycle best", group: "Plan & grow" },
  { href: "/analytics", label: "Analytics", hint: "Results", group: "Plan & grow" },
  { href: "/growth", label: "Growth", hint: "Team & DMs", group: "Plan & grow" },
  { href: "/account", label: "Account", hint: "Security", group: "System" },
  { href: "/resilience", label: "AI resilience", hint: "Providers", group: "System" },
];

export const NAV_GROUPS = ["Run", "Create", "Engage", "Plan & grow", "System"];

/** One-click starts, shown in Cmd+K empty state and the mobile
 *  Create sheet — the tasks that used to cost navigate-then-hunt.
 *  Wave 55: each action carries a stable `id`; i18n copy is keyed by
 *  id, never by href, so "Create a post" can land on the Manual tab
 *  (/studio?tab=manual, not the Saved default) without dropping its
 *  ES/HT label the way href-keyed copy did in Wave 47/53. */
export const quickActions = [
  { id: "create-post", href: "/studio?tab=manual", label: "Create a post", hint: "Studio" },
  { id: "new-agent", href: "/agents/new", label: "New agent", hint: "Agents" },
  { id: "new-influencer", href: "/influencers/new", label: "New influencer", hint: "Influencers" },
  { id: "connect-page", href: "/pages/connect", label: "Connect a Page", hint: "Pages" },
  { id: "capture-idea", href: "/ideas", label: "Capture an idea", hint: "Ideas" },
  { id: "reply-comments", href: "/comments", label: "Reply to comments", hint: "Comments" },
  { id: "open-calendar", href: "/scheduler", label: "Open the calendar", hint: "Scheduler" },
  { id: "team-invites", href: "/team", label: "Team & invites", hint: "Growth" },
];

/** Longest-prefix nav match (so /agents/health beats /agents). */
export function navMatch(pathname: string): NavItem | undefined {
  return navigation
    .filter((n) => pathname === n.href || pathname.startsWith(`${n.href}/`))
    .sort((a, b) => b.href.length - a.href.length)[0];
}

const SPECIAL_TITLES: [RegExp, string][] = [
  [/^\/agents\/new$/, "Create agent"],
  [/^\/agents\/[^/]+$/, "Edit agent"],
  [/^\/influencers\/new$/, "Create influencer"],
  [/^\/influencers\/[^/]+$/, "Edit influencer"],
  [/^\/pages\/connect\/callback$/, "Connect with Facebook"],
  [/^\/pages\/connect$/, "Connect Facebook Pages"],
  [/^\/activity\/jobs\/[^/]+$/, "Generation job"],
  [/^\/team$/, "Team"],
];

/** Per-route document title — before Wave 13A every tab read the same
 *  root title, so tabs/history/back were indistinguishable. */
export function titleForPath(pathname: string): string {
  const special = SPECIAL_TITLES.find(([re]) => re.test(pathname))?.[1];
  const label = special ?? navMatch(pathname)?.label ?? "Agentic Panel";
  return `${label} · Agentic Panel`;
}

export type Crumb = { label: string; href?: string };

/** Breadcrumb trail for sub-routes (depth >= 2); [] on top-level pages
 *  where the sidebar already says where you are. */
export function breadcrumbsForPath(pathname: string): Crumb[] {
  const segments = pathname.split("/").filter(Boolean);
  if (segments.length < 2) return [];
  const crumbs: Crumb[] = [];
  let path = "";
  segments.forEach((segment, i) => {
    path += `/${segment}`;
    const last = i === segments.length - 1;
    const special = SPECIAL_TITLES.find(([re]) => re.test(path))?.[1];
    const nav = navigation.find((n) => n.href === path);
    const label =
      special ??
      nav?.label ??
      (/^\d+$/.test(segment) ? "Detail" : segment.replace(/-/g, " ").replace(/^\w/, (c) => c.toUpperCase()));
    crumbs.push(last ? { label } : { label, href: path });
  });
  // A trail whose parents are not real pages (e.g. /activity/jobs/3 ->
  // /activity/jobs 404s) keeps only linkable parents.
  return crumbs.filter(
    (c) => !c.href || navigation.some((n) => n.href === c.href) || c.href === "/pages/connect",
  );
}
