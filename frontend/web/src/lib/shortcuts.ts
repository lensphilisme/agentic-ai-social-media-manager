/**
 * Wave 56: the shortcut table lives in a light lib module so
 * DeferredChrome (already in the layout chunk) can answer `n` /
 * g-keys / `?` from first paint, before the lazy KeyboardShortcuts
 * chunk (which also carries HelpCenter) idle-mounts. One table, two
 * handlers, no drift: KeyboardShortcuts re-exports this for the
 * Help Center table.
 */
/** g + key navigation (press g, then the key). */
export const SHORTCUTS: { keys: string; label: string; href: string }[] = [
  { keys: "g d", label: "Dashboard", href: "/dashboard" },
  { keys: "g a", label: "Agents", href: "/agents" },
  { keys: "g h", label: "Agent health", href: "/agents/health" },
  { keys: "g f", label: "Influencers", href: "/influencers" },
  { keys: "g t", label: "Templates", href: "/templates" },
  { keys: "g p", label: "Pages", href: "/pages" },
  { keys: "g o", label: "Topics", href: "/topics" },
  { keys: "g s", label: "Studio", href: "/studio" },
  { keys: "g v", label: "Inspiration (viral bank)", href: "/inspiration" },
  { keys: "g m", label: "Comments", href: "/comments" },
  { keys: "g l", label: "Scheduler", href: "/scheduler" },
  { keys: "g y", label: "Activity", href: "/activity" },
  { keys: "g r", label: "Analytics", href: "/analytics" },
  { keys: "g e", label: "Engagement", href: "/engagement" },
  { keys: "g b", label: "Browser", href: "/browser" },
  { keys: "g u", label: "Account", href: "/account" },
  // Wave 13A: these five destinations had no shortcut at all.
  { keys: "g i", label: "Ideas", href: "/ideas" },
  { keys: "g j", label: "Series", href: "/series" },
  { keys: "g n", label: "Notifications", href: "/notifications" },
  { keys: "g c", label: "Evergreen (recycle)", href: "/scheduler/evergreen" },
  { keys: "g w", label: "Growth", href: "/growth" },
  // Wave 53 speed audit: Resilience + Team had no shortcut, and the
  // most common action of all — create a post — needed Cmd+K + typing
  // or a sidebar hunt landing on Studio's Saved tab. `n` goes straight
  // to the Manual (typed post) tab: 1 keystroke from anywhere.
  { keys: "g z", label: "AI resilience", href: "/resilience" },
  { keys: "g k", label: "Team & invites", href: "/team" },
  { keys: "n", label: "Create a post (Manual Studio)", href: "/studio?tab=manual" },
];
