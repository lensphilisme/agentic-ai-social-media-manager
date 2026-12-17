"use client";

import { useRef } from "react";
import { useRouter } from "next/navigation";

/**
 * Analytics filter bar. Filters and the active tab both live in the URL
 * search params, so refresh / Back / a shared link restore the exact
 * view. The tab is switched client-side via history.pushState (see
 * SectionTabs urlTabParam), so on submit the hidden tab field is read
 * from the current URL — not from the server render, which would be
 * stale after a tab click.
 */
export function AnalyticsFilters({
  filters,
  activeTab,
  agentOptions,
  pageOptions,
}: {
  filters: { agent_id: string; page_id: string; date_from: string; date_to: string };
  activeTab: string;
  agentOptions: { id: number; name: string }[];
  pageOptions: { id: number; page_name: string | null; platform: string }[];
}) {
  const tabRef = useRef<HTMLInputElement | null>(null);
  const router = useRouter();

  function currentTab(): string {
    if (typeof window === "undefined") return activeTab;
    return new URLSearchParams(window.location.search).get("tab") || activeTab;
  }

  return (
    <form
      method="get"
      action="/analytics"
      aria-label="Analytics filters"
      className="rounded-2xl border border-stroke bg-surface p-4"
      onSubmit={() => {
        if (tabRef.current) tabRef.current.value = currentTab();
      }}
    >
      <input ref={tabRef} type="hidden" name="tab" defaultValue={activeTab} />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm text-muted">From
          <input type="date" name="date_from" defaultValue={filters.date_from} className="field mt-1" />
        </label>
        <label className="text-sm text-muted">To
          <input type="date" name="date_to" defaultValue={filters.date_to} className="field mt-1" />
        </label>
        <label className="text-sm text-muted">Agent
          <select name="agent_id" defaultValue={filters.agent_id} className="field mt-1">
            <option value="">All agents</option>
            {agentOptions.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
        <label className="text-sm text-muted">Page
          <select name="page_id" defaultValue={filters.page_id} className="field mt-1">
            <option value="">All pages</option>
            {pageOptions.map((pg) => (
              <option key={pg.id} value={pg.id}>{pg.page_name || `${pg.platform} page ${pg.id}`}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="submit" className="action action-primary">Apply filters</button>
        <a
          href="/analytics"
          className="action"
          onClick={(event) => {
            // Clearing filters keeps the section you are looking at.
            event.preventDefault();
            router.push(`/analytics?tab=${encodeURIComponent(currentTab())}`);
          }}
        >
          Clear
        </a>
        <span className="text-xs text-muted-2">
          Dates use your account timezone. Filters apply to every tab below.
        </span>
      </div>
    </form>
  );
}
