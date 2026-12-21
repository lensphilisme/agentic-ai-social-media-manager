"use client";

import { useEffect, useState } from "react";
import { matchesSearch } from "@/lib/studio-speed";

/**
 * Wave 29: instant search over a server-rendered template gallery.
 * Cards carry data-gallery-item + data-search; filtering toggles the
 * hidden attribute in place — no refetch, previews already loaded stay
 * loaded, and the full gallery is still in the initial HTML.
 */
export function GalleryFilter({
  targetId,
  label,
  total,
}: {
  targetId: string;
  label: string;
  total: number;
}) {
  const [query, setQuery] = useState("");
  const [shown, setShown] = useState(total);

  // Wave 53: leaving for Studio and coming back used to lose the
  // gallery search. Restore it for this tab session.
  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(`agentic:gallery:${targetId}`);
      if (saved) window.setTimeout(() => apply(saved), 0);
    } catch { /* ignore */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function apply(next: string) {
    setQuery(next);
    try {
      if (next) sessionStorage.setItem(`agentic:gallery:${targetId}`, next);
      else sessionStorage.removeItem(`agentic:gallery:${targetId}`);
    } catch { /* ignore */ }
    const root = document.getElementById(targetId);
    if (!root) return;
    let count = 0;
    root.querySelectorAll<HTMLElement>("[data-gallery-item]").forEach((item) => {
      const match = matchesSearch(next, [item.dataset.search || item.textContent || ""]);
      item.hidden = !match;
      if (match) count += 1;
    });
    setShown(count);
  }

  if (total < 4) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="sr-only" htmlFor={`${targetId}-search`}>Search {label}</label>
      <input
        id={`${targetId}-search`}
        type="search"
        value={query}
        onChange={(e) => apply(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Escape") apply(""); }}
        placeholder={`Search ${total} ${label}…`}
        className="min-h-11 min-w-0 flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground"
      />
      <span className="text-xs text-muted" role="status">
        {query ? `Showing ${shown} of ${total}` : `${total} templates`}
      </span>
      {query && shown === 0 ? (
        <button type="button" className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
          onClick={() => apply("")}>
          No match — show all
        </button>
      ) : query ? (
        <button type="button" className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2"
          onClick={() => apply("")}>
          Clear
        </button>
      ) : null}
    </div>
  );
}
