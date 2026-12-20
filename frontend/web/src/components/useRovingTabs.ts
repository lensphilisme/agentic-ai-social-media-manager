"use client";

import { useRef, type KeyboardEvent } from "react";

/**
 * WAI-APG tabs keyboard pattern shared by the Studio, Engagement and
 * influencer-editor tab bars (SectionTabs has its own copy): only the
 * selected tab is in the tab order, ArrowLeft/ArrowRight move between
 * tabs (wrapping), Home/End jump to the ends, and activation follows
 * focus. Pair with `tabIndex={selected ? 0 : -1}` on each tab and
 * `id`/`aria-controls` + panel `role="tabpanel"`/`aria-labelledby`.
 */
export function useRovingTabs(count: number, onSelect: (index: number) => void) {
  const refs = useRef<(HTMLButtonElement | null)[]>([]);
  const onKeyDown = (event: KeyboardEvent, index: number) => {
    let next: number | null = null;
    if (event.key === "ArrowRight") next = index === count - 1 ? 0 : index + 1;
    else if (event.key === "ArrowLeft") next = index === 0 ? count - 1 : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = count - 1;
    if (next === null) return;
    event.preventDefault();
    onSelect(next);
    refs.current[next]?.focus();
  };
  const tabRef = (index: number) => (el: HTMLButtonElement | null) => {
    refs.current[index] = el;
  };
  return { onKeyDown, tabRef };
}
