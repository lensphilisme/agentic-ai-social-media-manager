"use client";

import { useEffect, useRef, useState } from "react";
import { SearchableSelect } from "@/components/FormKit";
import { DateRangePresets } from "@/components/FormKitToast";
import { useRouter } from "next/navigation";
import { writeUrlParams } from "@/lib/url-state";

const STORAGE_KEY = "agentic:analytics-filters:v1";
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

type StoredFilters = {
  agent_id: string; page_id: string; date_from: string; date_to: string;
};

/**
 * Analytics filter bar. Filters and the active tab both live in the URL
 * search params, so refresh / Back / a shared link restore the exact
 * view. The tab is switched client-side via history.pushState (see
 * SectionTabs urlTabParam), so on submit the hidden tab field is read
 * from the current URL — not from the server render, which would be
 * stale after a tab click.
 *
 * Wave 24: applied filters are also remembered on this device, so
 * leaving Analytics and returning via the nav (no query string)
 * restores the last view instead of resetting every visit. An
 * explicit URL always wins; Clear forgets the memory. Restored
 * agent/page ids are validated against the current options and dates
 * against format/range, so a deleted agent or stale range can never
 * restore into a 400/404 page.
 */
export function AnalyticsFilters({
  filters,
  activeTab,
  agentOptions,
  pageOptions,
  invalidParams = [],
  urlFiltersPresent = false,
}: {
  filters: { agent_id: string; page_id: string; date_from: string; date_to: string };
  activeTab: string;
  agentOptions: { id: number; name: string }[];
  pageOptions: { id: number; page_name: string | null; platform: string }[];
  /** Wave 64: params the server rejected (deleted agent/page,
   *  impossible/reversed dates, malformed post id) — scrubbed from
   *  the URL on mount so a copied link is the clean exact view. */
  invalidParams?: string[];
  /** Any filter param was present in the URL, valid or not: an
   *  explicit (even broken) link must not trigger device-memory
   *  restore over the top of it. */
  urlFiltersPresent?: boolean;
}) {
  const tabRef = useRef<HTMLInputElement | null>(null);
  const router = useRouter();
  const [dateFrom, setDateFrom] = useState(filters.date_from);
  const [dateTo, setDateTo] = useState(filters.date_to);
  const [agentId, setAgentId] = useState(filters.agent_id);
  const [pageId, setPageId] = useState(filters.page_id);

  const hasUrlFilters = Boolean(
    filters.agent_id || filters.page_id || filters.date_from || filters.date_to,
  );
  const dateError =
    dateFrom && dateTo && dateFrom > dateTo
      ? "The end date must be after the start date."
      : dateFrom && dateTo &&
          (Date.parse(dateTo) - Date.parse(dateFrom)) / 86400000 > 366
        ? "Pick a date range of a year or less."
        : null;

  // Scrub server-rejected params once on mount (replace: the broken
  // link never becomes a Back step). Declared before the restore
  // effect so the URL is clean before anything reads it.
  useEffect(() => {
    if (!invalidParams.length) return;
    writeUrlParams(
      Object.fromEntries(invalidParams.map((key) => [key, null])), "replace");
    // Once on mount with the server-provided verdict.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (hasUrlFilters || urlFiltersPresent) return;
    try {
      const raw = window.localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      const stored = JSON.parse(raw) as Partial<StoredFilters>;
      const params = new URLSearchParams();
      params.set("tab", currentTab());
      if (stored.agent_id && agentOptions.some((a) => String(a.id) === stored.agent_id)) {
        params.set("agent_id", stored.agent_id);
      }
      if (stored.page_id && pageOptions.some((pg) => String(pg.id) === stored.page_id)) {
        params.set("page_id", stored.page_id);
      }
      const from = stored.date_from && DATE_RE.test(stored.date_from) ? stored.date_from : "";
      const to = stored.date_to && DATE_RE.test(stored.date_to) ? stored.date_to : "";
      if (from && to && (from > to || (Date.parse(to) - Date.parse(from)) / 86400000 > 366)) {
        // stale/invalid range: drop the dates, keep agent/page memory
      } else {
        if (from) params.set("date_from", from);
        if (to) params.set("date_to", to);
      }
      if ([...params.keys()].length > 1) {
        router.replace(`/analytics?${params.toString()}`);
      }
    } catch {
      /* private mode / corrupt storage: filters just don't restore */
    }
    // Restore once on mount; options/tab are the server-rendered ones.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function remember(next: StoredFilters) {
    try {
      if (next.agent_id || next.page_id || next.date_from || next.date_to) {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } else {
        window.localStorage.removeItem(STORAGE_KEY);
      }
    } catch {
      /* preferences just won't persist */
    }
  }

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
      onSubmit={(event) => {
        if (dateError) {
          event.preventDefault();
          return;
        }
        if (tabRef.current) tabRef.current.value = currentTab();
        remember({
          agent_id: agentId, page_id: pageId,
          date_from: dateFrom, date_to: dateTo,
        });
      }}
    >
      <input ref={tabRef} type="hidden" name="tab" defaultValue={activeTab} />
      <input type="hidden" name="agent_id" value={agentId} />
      <input type="hidden" name="page_id" value={pageId} />
      <div className="mb-3">
        <DateRangePresets from={dateFrom} through={dateTo}
          onPick={(from, through) => { setDateFrom(from); setDateTo(through); }} />
      </div>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm text-muted">From
          <input type="date" name="date_from" value={dateFrom}
            aria-invalid={dateError ? true : undefined}
            onChange={(e) => setDateFrom(e.target.value)} className="field mt-1" />
        </label>
        <label className="text-sm text-muted">To
          <input type="date" name="date_to" value={dateTo}
            aria-invalid={dateError ? true : undefined}
            onChange={(e) => setDateTo(e.target.value)} className="field mt-1" />
        </label>
        <SearchableSelect label="Agent" value={agentId} allowEmptyLabel="All agents"
          options={agentOptions.map((a) => ({ value: String(a.id), label: a.name }))}
          onChange={setAgentId} />
        <SearchableSelect label="Page" value={pageId} allowEmptyLabel="All pages"
          options={pageOptions.map((pg) => ({
            value: String(pg.id),
            label: pg.page_name || `${pg.platform} page ${pg.id}`,
          }))}
          onChange={setPageId} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="submit" disabled={Boolean(dateError)} className="action action-primary">Apply filters</button>
        {dateError ? (
          <span role="alert" className="text-xs text-danger">{dateError}</span>
        ) : null}
        <a
          href="/analytics"
          className="action"
          onClick={(event) => {
            // Clearing filters keeps the section you are looking at,
            // and forgets the remembered view so it does not restore.
            event.preventDefault();
            remember({ agent_id: "", page_id: "", date_from: "", date_to: "" });
            router.push(`/analytics?tab=${encodeURIComponent(currentTab())}`);
          }}
        >
          Clear
        </a>
        <span className="text-xs text-muted-2">
          Dates use your account timezone. Filters apply to every tab below and are remembered on this device.
        </span>
      </div>
    </form>
  );
}
