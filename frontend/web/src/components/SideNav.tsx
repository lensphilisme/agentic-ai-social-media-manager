"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { NAV_GROUPS, navMatch, type NavItem } from "./navigation";
import { toggleFavorite, useFavorites, useRecents } from "@/lib/nav-prefs";
import { apiPrefetch } from "@/lib/api";
import { groupLabel, localizedNavigation, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

// Wave 21 intent prefetch: hovering a destination warms the data its
// first screen needs, so the click lands on content, not a spinner.
// (Link already prefetches the route shell in production.)
const INTENT_PREFETCH: Record<string, string[]> = {
  "/templates": ["/templates/picker"],
  "/agents": ["/templates/picker"],
  "/influencers": ["/templates/picker"],
  "/notifications": ["/notifications?unread_only=false&limit=50&offset=0"],
};

/**
 * Wave 13A sidebar: grouped destinations, a Pinned section (star any
 * row; remembered on this device), a Recent section for one-click
 * return trips, and a search entry that opens Cmd+K. Before: one flat
 * 21-item list, every return trip was a fresh scan.
 */
export function SideNav() {
  const pathname = usePathname();
  const [locale] = useLocale();
  const navItems = localizedNavigation(locale);
  const favorites = useFavorites();
  const recents = useRecents();
  const activeHref = navMatch(pathname)?.href;
  const byHref = new Map(navItems.map((n) => [n.href, n]));
  const pinned = favorites.map((h) => byHref.get(h)).filter((n): n is NavItem => Boolean(n));
  const recent = recents
    .filter((h) => h !== activeHref && !favorites.includes(h))
    .map((h) => byHref.get(h))
    .filter((n): n is NavItem => Boolean(n))
    .slice(0, 4);

  function row(item: NavItem, keyPrefix: string) {
    const active = activeHref === item.href;
    const isPinned = favorites.includes(item.href);
    return (
      <li key={`${keyPrefix}-${item.href}`} className="group relative">
        <Link
          href={item.href}
          onMouseEnter={() => {
            for (const path of INTENT_PREFETCH[item.href] ?? []) apiPrefetch(path);
          }}
          aria-current={active ? "page" : undefined}
          className={`flex min-h-11 items-center justify-between gap-2 rounded-xl py-2 pr-11 pl-3 text-sm ${
            active
              ? "bg-[color-mix(in_srgb,var(--success)_13%,transparent)] font-semibold text-foreground shadow-[inset_3px_0_0_var(--accent-2)]"
              : "text-foreground/75 hover:bg-surface-2"
          }`}
        >
          <span className="shrink-0">{item.label}</span>
          <span className={`min-w-0 truncate text-right text-xs ${active ? "text-success" : "text-muted"}`}>{item.hint}</span>
        </Link>
        <button
          type="button"
          aria-pressed={isPinned}
          aria-label={t(locale, isPinned ? "unpin" : "pin", { label: item.label })}
          title={t(locale, isPinned ? "unpinTitle" : "pinTitle")}
          onClick={() => toggleFavorite(item.href)}
          className={`absolute top-1/2 right-0 flex min-h-11 w-11 -translate-y-1/2 items-center justify-center rounded-lg text-sm transition-opacity ${
            isPinned
              ? "text-[var(--accent)] opacity-100"
              : "text-muted opacity-0 group-hover:opacity-70 focus-visible:opacity-100"
          }`}
        >
          <span aria-hidden="true">{isPinned ? "★" : "☆"}</span>
        </button>
      </li>
    );
  }

  return (
    <aside aria-label="Sidebar" className="sticky top-0 flex h-dvh flex-col overflow-y-auto border-r border-stroke bg-surface">
      <div className="px-5 pt-6 pb-3">
        <div className="font-serif text-lg">Agentic Panel</div>
        <p className="mt-1 text-sm text-muted">{t(locale, "tagline")}</p>
        <button
          type="button"
          onClick={() => window.dispatchEvent(new Event("agentic:open-search"))}
          aria-haspopup="dialog"
          aria-keyshortcuts="Control+K Meta+K"
          className="mt-3 flex min-h-11 w-full items-center justify-between gap-2 rounded-xl border border-stroke bg-inset-2 px-3 text-sm text-muted hover:text-foreground"
        >
          <span className="truncate">{t(locale, "jumpTo")}</span>
          <kbd className="shrink-0 rounded border border-stroke-2 bg-surface px-1.5 py-0.5 font-mono text-xs whitespace-nowrap">Ctrl K</kbd>
        </button>
      </div>
      <nav aria-label={t(locale, "mainNav")} className="px-3 pb-6">
        {pinned.length ? (
          <>
            <h2 className="px-3 pt-2 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{t(locale, "pinned")}</h2>
            <ul className="space-y-1">{pinned.map((item) => row(item, "pin"))}</ul>
          </>
        ) : null}
        {recent.length ? (
          <>
            <h2 className="px-3 pt-4 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{t(locale, "recent")}</h2>
            <ul className="space-y-1">{recent.map((item) => row(item, "recent"))}</ul>
          </>
        ) : null}
        {NAV_GROUPS.map((group) => (
          <div key={group}>
            <h2 className="px-3 pt-4 pb-1 text-xs font-semibold tracking-wide text-muted uppercase">{groupLabel(locale, group)}</h2>
            <ul className="space-y-1">
              {navItems.filter((n) => n.group === group).map((item) => row(item, "nav"))}
            </ul>
          </div>
        ))}
      </nav>
      <p className="mt-auto px-5 pb-5 text-xs text-muted">{t(locale, "shortcutsHint")}</p>
    </aside>
  );
}
