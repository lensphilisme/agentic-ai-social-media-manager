"use client";

import { useEffect, useRef } from "react";
import { usePathname } from "next/navigation";

/**
 * SPA route changes do not move focus by themselves: after tapping a nav
 * link, keyboard/screen-reader focus stayed on the (persistent) nav
 * while the page underneath changed, with no announcement. On pathname
 * change (not first load, not query-only filter/tab changes) move focus
 * to the new page's <h1> so the new page is announced from its title.
 *
 * The h1 may not exist yet when the pathname changes (loading fallback
 * during a slow route), so keep looking briefly instead of settling
 * for <main> — landing on main announces the whole page text. Only
 * steal focus while it is still on <body> or the nav link that was
 * activated; if the user has already tabbed somewhere, leave them.
 */
export function RouteFocus() {
  const pathname = usePathname();
  const previous = useRef(pathname);
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    let cancelled = false;
    let attempts = 0;
    const tryFocus = () => {
      if (cancelled) return;
      const main = document.getElementById("main-content");
      const heading = main?.querySelector<HTMLElement>("h1");
      const active = document.activeElement;
      const focusIsIdle =
        !active || active === document.body || active === main ||
        (active instanceof HTMLAnchorElement && active.getAttribute("href") === pathname);
      if (!focusIsIdle) return;
      if (heading) {
        if (!heading.hasAttribute("tabindex")) heading.tabIndex = -1;
        heading.focus({ preventScroll: true });
        return;
      }
      attempts += 1;
      if (attempts < 40) {
        window.setTimeout(tryFocus, 50);
      } else {
        main?.focus({ preventScroll: true });
      }
    };
    tryFocus();
    return () => { cancelled = true; };
  }, [pathname]);
  return null;
}
