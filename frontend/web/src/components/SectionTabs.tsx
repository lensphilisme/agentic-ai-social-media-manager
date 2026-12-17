"use client";

import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { TabScroller } from "@/components/TabScroller";

export type SectionTab = { id: string; label: string; count?: string; content: ReactNode };

/**
 * One section visible at a time — for long gallery/dashboard pages where
 * stacking every section makes the page feel endless. The active tab is the
 * only section rendered, so the page never scrolls past a wall of cards.
 * Tab state is local; content is passed in from the server component.
 *
 * `keepMounted` renders every tab's content and hides the inactive ones
 * instead of unmounting them. Use it when a tab holds an uncontrolled form
 * (e.g. Account): switching tabs must not wipe what the user typed.
 * Default (unmount inactive) stays for heavy read-only galleries.
 */
export function SectionTabs({ tabs, defaultTab, keepMounted }: { tabs: SectionTab[]; defaultTab?: string; keepMounted?: boolean }) {
  const [active, setActive] = useState(defaultTab || tabs[0]?.id);
  const current = tabs.find((t) => t.id === active) || tabs[0];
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
            id={`tab-${t.id}`}
            type="button"
            role="tab"
            aria-selected={t.id === current?.id}
            aria-controls={`tabpanel-${t.id}`}
            tabIndex={t.id === current?.id ? 0 : -1}
            aria-label={t.count ? `${t.label} (${t.count})` : t.label}
            onClick={() => setActive(t.id)}
            onKeyDown={(event) => onKeyDown(event, index)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === current?.id
                ? "border-emerald-400/60 bg-emerald-400/15 text-success"
                : "border-stroke bg-white/[0.03] text-muted hover:bg-surface-2"
            }`}
          >
            {t.label}
            {t.count ? <span className="ml-1.5 text-xs text-muted">({t.count})</span> : null}
          </button>
        ))}
      </TabScroller>
      {keepMounted ? (
        tabs.map((t) => (
          <div key={t.id} id={`tabpanel-${t.id}`} role="tabpanel" aria-labelledby={`tab-${t.id}`} hidden={t.id !== current?.id}>
            {t.content}
          </div>
        ))
      ) : (
        <div key={current?.id} id={current ? `tabpanel-${current.id}` : undefined} role="tabpanel" aria-labelledby={current ? `tab-${current.id}` : undefined}>{current?.content}</div>
      )}
    </div>
  );
}

/** Sticky in-page section nav for dashboards (Analytics, etc.). */
export function SectionNav({ links }: { links: { id: string; label: string }[] }) {
  return (
    <TabScroller as="nav" label="Page sections">
      {links.map((l) => (
        <a
          key={l.id}
          href={`#${l.id}`}
          className="shrink-0 rounded-full border border-stroke bg-white/[0.03] px-4 py-2 text-sm text-foreground/70 hover:bg-surface-2 hover:text-foreground"
        >
          {l.label}
        </a>
      ))}
    </TabScroller>
  );
}
