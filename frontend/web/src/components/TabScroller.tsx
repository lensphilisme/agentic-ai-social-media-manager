"use client";

import { useCallback, useEffect, useRef, type ReactNode } from "react";
import { scrollBehavior } from "@/lib/motion";

/**
 * Horizontally scrolling tab bar with edge-fade affordance.
 *
 * On a phone most tab bars overflow (Templates showed 2 of 5 tabs with no
 * hint the rest existed). This wrapper fades whichever edge still has
 * tabs beyond it (data-fade-* + .tab-scroll mask in globals.css) and
 * scrolls the active tab into view on mount and whenever it changes.
 * Mark the active tab with aria-selected="true" (role="tab") or
 * aria-current — both are recognised.
 */
export function TabScroller({
  label,
  children,
  as = "div",
}: {
  label: string;
  children: ReactNode;
  as?: "div" | "nav";
}) {
  const ref = useRef<HTMLDivElement | null>(null);

  const updateFades = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    const max = el.scrollWidth - el.clientWidth;
    el.dataset.fadeLeft = String(el.scrollLeft > 4);
    el.dataset.fadeRight = String(max > 4 && el.scrollLeft < max - 4);
  }, []);

  const scrollActiveIntoView = useCallback(() => {
    const el = ref.current;
    const active = el?.querySelector<HTMLElement>(
      '[aria-selected="true"], [aria-current="page"], [aria-current="true"]',
    );
    if (!el || !active) return;
    // Wave 117: scrollIntoView({inline:"nearest"}) leaves a partially
    // visible active tab cut at the edge (arrow-key focus landed with
    // the tab half off-screen at 390px). Adjust scrollLeft directly so
    // the whole tab is inside the scroller, with a small pad.
    const pad = 8;
    const box = el.getBoundingClientRect();
    const tab = active.getBoundingClientRect();
    let delta = 0;
    if (tab.left < box.left + pad) delta = tab.left - box.left - pad;
    else if (tab.right > box.right - pad) delta = tab.right - box.right + pad;
    if (delta) el.scrollBy({ left: delta, behavior: scrollBehavior() });
  }, []);

  useEffect(() => {
    updateFades();
    scrollActiveIntoView();
    const el = ref.current;
    if (!el) return;
    const observer = new ResizeObserver(updateFades);
    observer.observe(el);
    // Active tab changes are attribute mutations on the children.
    const mutations = new MutationObserver(() => {
      updateFades();
      scrollActiveIntoView();
    });
    mutations.observe(el, { attributes: true, attributeFilter: ["aria-selected", "aria-current"], subtree: true });
    return () => {
      observer.disconnect();
      mutations.disconnect();
    };
  }, [updateFades, scrollActiveIntoView]);

  const className = "tab-scroll flex gap-2 overflow-x-auto pb-1";
  if (as === "nav") {
    return (
      <nav
        ref={ref as React.RefObject<HTMLElement>}
        aria-label={label}
        className={className}
        onScroll={updateFades}
      >
        {children}
      </nav>
    );
  }
  return (
    <div ref={ref} role="tablist" aria-label={label} className={className} onScroll={updateFades}>
      {children}
    </div>
  );
}
