"use client";

import { useEffect } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { navMatch } from "./navigation";
import { localizedBreadcrumbs, localizedTitle, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";
import { recordRecent } from "@/lib/nav-prefs";

/**
 * Wave 13A route chrome: per-route document title (tabs/history were
 * all identical), recent-destination tracking for the sidebar /
 * Cmd+K / mobile drawer, and breadcrumbs on sub-routes so returning
 * to the parent list is one tap instead of a sidebar hunt.
 */
export function RouteChrome() {
  const pathname = usePathname();
  const [locale] = useLocale();

  useEffect(() => {
    document.title = localizedTitle(locale, pathname);
    const match = navMatch(pathname);
    if (match && match.href === pathname) recordRecent(match.href);
  }, [pathname, locale]);

  const crumbs = localizedBreadcrumbs(locale, pathname);
  if (!crumbs.length) return null;
  return (
    <nav aria-label={t(locale, "breadcrumb")} className="mb-1.5 md:mb-3">
      <ol className="flex flex-wrap items-center gap-1 text-sm text-muted">
        {crumbs.map((crumb, i) => (
          <li key={`${crumb.label}-${i}`} className="flex items-center gap-1">
            {i > 0 ? (
          <svg aria-hidden="true" viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0 text-muted-2" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m9 5 7 7-7 7" /></svg>
        ) : null}
            {crumb.href ? (
              <Link
                href={crumb.href}
                className="flex min-h-11 items-center rounded-lg px-2 font-medium text-foreground/80 underline-offset-4 hover:bg-surface-2 hover:underline sm:min-h-0 sm:py-1"
              >
                {crumb.label}
              </Link>
            ) : (
              <span aria-current="page" className="max-w-[16rem] truncate px-2 py-1 font-medium text-foreground sm:max-w-xs">
                {crumb.label}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}
