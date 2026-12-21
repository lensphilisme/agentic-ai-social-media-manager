"use client";

import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { TabScroller } from "@/components/TabScroller";

export type SectionTab = { id: string; label: string; count?: string; content: ReactNode };

/**
 * One section visible at a time — for long gallery/dashboard pages where
 * stacking every section makes the page feel endless. The active tab is the
 * only section rendered, so the page never scrolls past a wall of cards.
 * Tab state is local; content is passed in from the server component.
 *
 * `keepMounted` keeps a tab's content mounted (hidden) after its first
 * visit instead of unmounting it. Use it when a tab holds an uncontrolled
 * form (e.g. Account): switching tabs must not wipe what the user typed.
 * Wave 21: unvisited tabs are NOT rendered at all — mounting every hidden
 * tab up front made Account/Templates fetch and render every panel
 * (AI settings, backup, media pools, caption editor…) on first paint.
 * Default (unmount inactive) stays for heavy read-only galleries.
 */
export function SectionTabs({ tabs, defaultTab, keepMounted, urlTabParam }: { tabs: SectionTab[]; defaultTab?: string; keepMounted?: boolean; urlTabParam?: string }) {
  const [active, setActiveState] = useState(defaultTab || tabs[0]?.id);
  const [visited, setVisited] = useState<string[]>([defaultTab || tabs[0]?.id].filter(Boolean) as string[]);
  const markVisited = (id: string) =>
    setVisited((prev) => (prev.includes(id) ? prev : [...prev, id]));
  // Server navigation can change defaultTab without remounting (e.g.
  // Analytics top-post link -> ?tab=top-posts): follow it, or the URL
  // and the visible section disagree. Tab clicks use pushState and
  // do not change the prop, so they are unaffected.
  const [prevDefaultTab, setPrevDefaultTab] = useState(defaultTab);
  if (defaultTab !== prevDefaultTab) {
    setPrevDefaultTab(defaultTab);
    if (defaultTab && tabs.some((t) => t.id === defaultTab)) {
      setActiveState(defaultTab);
      markVisited(defaultTab);
    }
  }
  // Optional URL sync (Analytics): the tab lives in ?tab=… so refresh,
  // sharing and Back/Forward keep the same section. pushState is used
  // instead of router navigation — every tab's content is already here,
  // so switching must not refetch the page. Filters already in the URL
  // are preserved untouched.
  const setActive = (id: string) => {
    setActiveState(id);
    markVisited(id);
    if (urlTabParam && typeof window !== "undefined") {
      const url = new URL(window.location.href);
      if (url.searchParams.get(urlTabParam) !== id) {
        url.searchParams.set(urlTabParam, id);
        window.history.pushState(null, "", url);
      }
    }
  };
  useEffect(() => {
    if (!urlTabParam) return;
    const syncFromUrl = () => {
      const tab = new URLSearchParams(window.location.search).get(urlTabParam);
      const valid = tabs.some((t) => t.id === tab);
      // Wave 60: an invalid ?tab= falls back to the default and is
      // scrubbed, so copying the link does not perpetuate the bad
      // value. A missing param means the default view.
      if (tab !== null && !valid) {
        const url = new URL(window.location.href);
        url.searchParams.delete(urlTabParam);
        window.history.replaceState(null, "", url);
      }
      const next = valid ? (tab as string) : defaultTab || tabs[0]?.id;
      setActiveState(next);
      if (next) markVisited(next);
    };
    // Wave 60: honor ?tab= on first load too, not only on popstate.
    // Client-only surfaces (Account) hard-code defaultTab, so a shared
    // /account?tab=security link used to open Profile. Deferred so
    // SSR/first paint agree (no hydration mismatch); server surfaces
    // (Analytics) already pass the URL tab as defaultTab, making this
    // a no-op there. SettingsFinder dispatches popstate to reuse it.
    const timer = window.setTimeout(syncFromUrl, 0);
    window.addEventListener("popstate", syncFromUrl);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("popstate", syncFromUrl);
    };
    // tabs/defaultTab are stable per page render; re-binding is harmless.
  }, [urlTabParam, tabs, defaultTab]);
  const current = tabs.find((t) => t.id === active) || tabs[0];
  // Wave 40: tab ids were global (`tab-<id>`), so two SectionTabs on
  // one page (or a tab id reused by another widget) produced duplicate
  // ids and aria-labelledby pointing at the wrong tab. Prefix per
  // instance. aria-controls is only emitted for panels that are
  // actually rendered — pointing at unmounted tabpanels is a dangling
  // reference screen readers announce as a broken relationship.
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const panelRendered = (id: string) =>
    keepMounted ? visited.includes(id) || id === current?.id : id === current?.id;
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);
  // Roving tabindex + arrow/Home/End keys (WAI-APG tabs pattern).
  const onKeyDown = (event: KeyboardEvent, index: number) => {
    const last = tabs.length - 1;
    let next: number | null = null;
    if (event.key === "ArrowRight") next = index === last ? 0 : index + 1;
    else if (event.key === "ArrowLeft") next = index === 0 ? last : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    if (next === null) return;
    event.preventDefault();
    setActive(tabs[next].id);
    tabRefs.current[next]?.focus();
  };
  return (
    <div className="space-y-5">
      <TabScroller label="Page sections">
        {tabs.map((t, index) => (
          <button
            key={t.id}
            ref={(el) => { tabRefs.current[index] = el; }}
            id={`tab-${uid}-${t.id}`}
            type="button"
            role="tab"
            aria-selected={t.id === current?.id}
            aria-controls={panelRendered(t.id) ? `tabpanel-${uid}-${t.id}` : undefined}
            tabIndex={t.id === current?.id ? 0 : -1}
            aria-label={t.count ? `${t.label} (${t.count})` : t.label}
            onClick={() => setActive(t.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`min-h-11 shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === current?.id
                ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] text-success"
                : "border-stroke bg-surface text-muted hover:bg-surface-2"
            }`}
          >
            {t.label}
            {t.count ? <span className="ml-1.5 text-xs text-muted">({t.count})</span> : null}
          </button>
        ))}
      </TabScroller>
      {keepMounted ? (
        tabs
          .filter((t) => visited.includes(t.id) || t.id === current?.id)
          .map((t) => (
            <div key={t.id} id={`tabpanel-${uid}-${t.id}`} role="tabpanel" aria-labelledby={`tab-${uid}-${t.id}`} hidden={t.id !== current?.id}>
              {t.content}
            </div>
          ))
      ) : (
        <div key={current?.id} id={current ? `tabpanel-${uid}-${current.id}` : undefined} role="tabpanel" aria-labelledby={current ? `tab-${uid}-${current.id}` : undefined}>{current?.content}</div>
      )}
    </div>
  );
}

// Wave 90: SectionNav removed — no callers; this module ships in topics/account sync JS.
