"use client";

import { useState, type ReactNode } from "react";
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
  return (
    <div className="space-y-5">
      <TabScroller label="Page sections">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={t.id === current?.id}
            aria-label={t.count ? `${t.label} (${t.count})` : t.label}
            onClick={() => setActive(t.id)}
            className={`shrink-0 rounded-full border px-4 py-2 text-sm font-medium ${
              t.id === current?.id
                ? "border-emerald-400/60 bg-emerald-400/15 text-emerald-100"
                : "border-white/10 bg-white/[0.03] text-white/65 hover:bg-white/10"
            }`}
          >
            {t.label}
            {t.count ? <span className="ml-1.5 text-xs text-white/50">({t.count})</span> : null}
          </button>
        ))}
      </TabScroller>
      {keepMounted ? (
        tabs.map((t) => (
          <div key={t.id} hidden={t.id !== current?.id}>
            {t.content}
          </div>
        ))
      ) : (
        <div key={current?.id}>{current?.content}</div>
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
          className="shrink-0 rounded-full border border-white/10 bg-white/[0.03] px-4 py-2 text-sm text-white/70 hover:bg-white/10 hover:text-white"
        >
          {l.label}
        </a>
      ))}
    </TabScroller>
  );
}
