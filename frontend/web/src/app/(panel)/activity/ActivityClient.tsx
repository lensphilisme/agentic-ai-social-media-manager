"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPostJson, friendlyApiError, friendlyNetworkError } from "@/lib/api";
import { dateRange, formatWhen } from "@/lib/display-time";
import { ListSkeleton } from "@/components/Skeleton";
import { EmptyState } from "@/components/EmptyState";
import { FieldError, SearchableSelect } from "@/components/FormKit";
import { DateRangePresets } from "@/components/FormKitToast";
import { readPref, sortRows, writePref } from "@/lib/form-utils";
import dynamic from "next/dynamic";

// Wave 71: generation jobs sit below the activity feed; load the
// panel chunk after first paint instead of in the route sync JS.
const JobsPanel = dynamic(
  () => import("@/components/JobsPanel").then((m) => m.JobsPanel),
  { loading: () => <ListSkeleton label="Loading generation jobs…" rows={2} /> },
);
import { normalizeOpsFeed, showingLabel } from "@/lib/ops-ux";
import { cleanRows, droppedNote, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";
import { writeUrlParams } from "@/lib/url-state";

type Entry = {
  id: string;
  kind: string;
  status: string;
  label: string;
  detail?: string | null;
  created_at: string | null;
  agent_name?: string | null;
  page_name?: string | null;
  target_id?: string | null;
  acknowledged?: boolean;
};
type Recommendation = {
  content_type: string;
  sample_size: number;
  avg_engagement_rate: number;
  recommendation: string;
};
type FilterOptions = { pages: { id: number; name: string }[]; agents: { id: number; name: string; page_id: number }[] };
const emptyFilters = { page: "", agent: "", kind: "", status: "", from: "", through: "" };
const eventTypes = {
  post: "Post delivery", reply: "Comment reply", reply_attempt: "Reply attempt", job: "Generation job",
  action: "Agent action", security: "Account security", credential: "Page connection", worker: "Worker health",
};
const statuses = ["draft", "pending", "review", "scheduled", "queued", "running", "publishing", "sending", "published", "replied", "succeeded", "completed", "failed", "uncertain", "overdue", "stalled", "stale", "reconnect", "canceled", "skipped", "reconciled", "recorded"];
const postStatuses = ["draft", "scheduled", "queued", "publishing", "published", "failed", "uncertain", "canceled"];

function destination(entry: Entry) {
  if (entry.kind === "job" && entry.target_id) return { label: "View job", href: "/activity/jobs/" + encodeURIComponent(entry.target_id) };
  if (entry.kind === "post" && entry.target_id) return { label: "Open post", href: "/studio?post=" + encodeURIComponent(entry.target_id) + "#saved" };
  if (entry.kind === "reply" || entry.kind === "reply_attempt") return { label: "Open Comments", href: "/comments?status=" + encodeURIComponent(entry.status) };
  if (entry.kind === "security") return { label: "Account security", href: "/account?tab=security" };
  if (entry.kind === "credential") return { label: "Reconnect Page", href: "/pages/connect" };
  return null;
}

function EventCard({ entry, zone, action }: { entry: Entry; zone: string; action?: React.ReactNode }) {
  const link = destination(entry);
  const context = [entry.agent_name, entry.page_name, entry.created_at ? formatWhen(entry.created_at, zone) : null].filter(Boolean).join(" · ");
  return (
    <article className="panel space-y-3">
      <div className="flex flex-wrap justify-between gap-2">
        <h3 className="break-words font-medium">{entry.label.replaceAll("_", " ")}</h3>
        <span className="status-pill">{entry.status}</span>
      </div>
      {entry.detail ? <p className="break-words text-sm text-muted">{entry.detail}</p> : null}
      {context ? <p className="text-xs text-muted">{context}</p> : null}
      {link || action ? (
        <div className="flex flex-wrap gap-2">
          {link ? <Link className="action" href={link.href}>{link.label}</Link> : null}
          {action}
        </div>
      ) : null}
    </article>
  );
}

export function ActivityClient({ zone, initialStatus = "", initialKind = "", initialPage = "", initialAgent = "", initialFrom = "", initialThrough = "" }: {
  zone: string; initialStatus?: string; initialKind?: string;
  initialPage?: string; initialAgent?: string; initialFrom?: string; initialThrough?: string;
}) {
  const [items, setItems] = useState<Entry[]>([]);
  const [alerts, setAlerts] = useState<Entry[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [recommendationDays, setRecommendationDays] = useState(30);
  const [options, setOptions] = useState<FilterOptions>({ pages: [], agents: [] });
  // Wave 60: the full applied filter view is deep-linkable
  // (?status=&kind=&page=&agent=&from=&through=); invalid values
  // fall back to unset. Applying pushes history; Back restores.
  const idOk = (v: string) => (/^\d+$/.test(v) ? v : "");
  const dateOk = (v: string) => (/^\d{4}-\d{2}-\d{2}$/.test(v) ? v : "");
  const seed = {
    page: idOk(initialPage), agent: idOk(initialAgent),
    kind: initialKind in eventTypes ? initialKind : "",
    status: statuses.includes(initialStatus) ? initialStatus : "",
    from: dateOk(initialFrom), through: dateOk(initialThrough),
  };
  const [filters, setFilters] = useState(seed);
  const [activityQuery, setActivityQuery] = useState(() => {
    const q = new URLSearchParams();
    if (seed.page) q.set("page_id", seed.page);
    if (seed.agent) q.set("agent_id", seed.agent);
    if (seed.kind) q.set("kind", seed.kind);
    if (seed.status) q.set("status", seed.status);
    try {
      for (const [key, value] of Object.entries(dateRange(seed.from, seed.through, zone))) {
        q.set(key, value);
      }
    } catch { /* invalid range: unfiltered feed, filters still shown */ }
    return q.toString();
  });
  const [scopeQuery, setScopeQuery] = useState(() => {
    const q = new URLSearchParams();
    if (seed.page) q.set("page_id", seed.page);
    if (seed.agent) q.set("agent_id", seed.agent);
    return q.toString();
  });
  const [loading, setLoading] = useState(true);
  const [dropped, setDropped] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [offset, setOffset] = useState(0);
  const [pageSize, setPageSize] = useState(() =>
    typeof window === "undefined" ? 25 : readPref<number>("agentic:activity:page-size", 25));
  const [pageSort, setPageSort] = useState("newest");
  const [from, setFrom] = useState("");
  const [through, setThrough] = useState("");
  const [reportStatus, setReportStatus] = useState("");
  const [exporting, setExporting] = useState(false);
  const [acknowledging, setAcknowledging] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [activityTotal, setActivityTotal] = useState<number | null>(null);
  const [alertTotal, setAlertTotal] = useState<number | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(() =>
    typeof window === "undefined" ? true
      : readPref<boolean>("agentic:activity:auto-refresh", true));
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const request = useRef<AbortController>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiGetJson<unknown>("/operations/filters", { signal: controller.signal })
      .then((choices) => {
        if (controller.signal.aborted) return;
        // Wave 69: bad filter choices drop; a wrong-shape payload
        // leaves empty choices + the error below, not a crash in
        // options.pages.map during render.
        if (!isRec(choices)) throw new Error("choices");
        const pages = cleanRows(choices.pages, (row) => {
          const id = idNum(row.id);
          return id === null ? null : { id, name: str(row.name, `Page #${id}`, 200) };
        }, (row) => row.id);
        const agents = cleanRows(choices.agents, (row) => {
          const id = idNum(row.id);
          return id === null ? null
            : { id, name: str(row.name, `Agent #${id}`, 200), page_id: num(row.page_id) };
        }, (row) => row.id);
        setOptions({ pages: pages.rows, agents: agents.rows });
        if (pages.dropped + agents.dropped > 0) {
          setDropped((cur) => cur + pages.dropped + agents.dropped);
        }
      })
      .catch(() => { if (!controller.signal.aborted) setError("Could not load Page and agent choices."); });
    return () => controller.abort();
  }, []);

  const load = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const options = { signal: controller.signal };
    const query = new URLSearchParams(activityQuery);
    query.set("offset", String(offset));
    query.set("limit", String(pageSize));
    if (debouncedSearch) query.set("q", debouncedSearch);
    query.set("include_total", "true");
    // Wave 50: summary rows (names/details deduplicated server-side),
    // normalized back to full rows below — this feed polls every 15s.
    query.set("summary", "true");
    const alertQuery = new URLSearchParams(activityQuery);
    // Search narrows alerts too, so acknowledge-all acts on exactly
    // the alerts the search is showing.
    if (debouncedSearch) alertQuery.set("q", debouncedSearch);
    alertQuery.set("unacknowledged_only", "true");
    alertQuery.set("include_total", "true");
    alertQuery.set("summary", "true");
    setLoading(true);
    try {
      // Wave 37 speed: recommendations (a windowed analytics scan)
      // load once per Page/agent scope below — not on every 15s poll
      // and not again on every page turn.
      const [activity, warnings] = await Promise.all([
        apiGetJson<unknown>("/operations/activity?" + query, options),
        apiGetJson<unknown>("/operations/alerts?" + alertQuery, options),
      ]);
      if (!controller.signal.aborted) {
        const activityFeed = normalizeOpsFeed(activity);
        const alertFeed = normalizeOpsFeed(warnings);
        // Wave 69: whole feed wrong shape = honest error + Refresh,
        // never a misleading empty log; bad rows drop + count.
        if (activityFeed.malformed || alertFeed.malformed) {
          throw new Error("Activity could not be loaded — the server sent an incomplete answer. Try Refresh in a moment.");
        }
        setDropped(activityFeed.dropped + alertFeed.dropped);
        setItems(activityFeed.items);
        setActivityTotal(activityFeed.total);
        setAlerts(alertFeed.items);
        setAlertTotal(alertFeed.total);
        setLastUpdated(new Date());
        setError("");
      }
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "Could not load activity.");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [activityQuery, offset, pageSize, debouncedSearch]);

  // Recommendations depend only on the Page/agent scope.
  useEffect(() => {
    const controller = new AbortController();
    apiGetJson<unknown>(
      "/operations/recommendations?" + scopeQuery, { signal: controller.signal })
      .then((insights) => {
        if (controller.signal.aborted) return;
        if (!isRec(insights) || !Array.isArray(insights.items)) {
          setRecommendations([]);
          return;
        }
        const cleaned = cleanRows(insights.items, (row) => {
          const contentType = str(row.content_type, "", 100);
          const rate = numOrNull(row.avg_engagement_rate);
          if (!contentType || rate === null) return null;
          return {
            content_type: contentType, sample_size: num(row.sample_size),
            avg_engagement_rate: rate,
            recommendation: str(row.recommendation, "", 1000),
          } satisfies Recommendation;
        }, (row) => row.content_type);
        setRecommendations(cleaned.rows);
        if (cleaned.dropped > 0) setDropped((cur) => cur + cleaned.dropped);
        setRecommendationDays(num(insights.days, 30) || 30);
      })
      .catch(() => { /* the activity feed itself surfaces load errors */ });
    return () => controller.abort();
  }, [scopeQuery]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedSearch(search.trim());
      setOffset(0);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    if (!autoRefresh) return () => {
      request.current?.abort();
      window.clearTimeout(kickoff);
    };
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, 15000);
    return () => {
      request.current?.abort();
      window.clearTimeout(kickoff);
      window.clearInterval(timer);
    };
  }, [load, autoRefresh]);

  async function acknowledge(id: string) {
    // Optimistic (Wave 37): the card leaves instantly instead of
    // waiting for a full activity+alerts reload; failure restores it.
    const snapshot = alerts;
    setAlerts((cur) => cur.filter((entry) => entry.id !== id));
    setAlertTotal((total) => (total === null ? total : Math.max(0, total - 1)));
    setAcknowledging(id);
    setError("");
    try {
      await apiPostJson("/operations/alerts/" + encodeURIComponent(id) + "/acknowledge", {});
      setNotice("Alert acknowledged. The underlying item is unchanged.");
    } catch (cause) {
      setAlerts(snapshot);
      setError(cause instanceof Error ? cause.message : "Could not acknowledge alert.");
      void load();
    } finally {
      setAcknowledging(null);
    }
  }

  // Wave 60: Back/Forward restore the applied filter view.
  useEffect(() => {
    const onPopState = () => {
      const params = new URLSearchParams(window.location.search);
      const next = {
        page: /^\d+$/.test(params.get("page") || "") ? params.get("page")! : "",
        agent: /^\d+$/.test(params.get("agent") || "") ? params.get("agent")! : "",
        kind: (params.get("kind") || "") in eventTypes ? params.get("kind")! : "",
        status: statuses.includes(params.get("status") || "") ? params.get("status")! : "",
        from: /^\d{4}-\d{2}-\d{2}$/.test(params.get("from") || "") ? params.get("from")! : "",
        through: /^\d{4}-\d{2}-\d{2}$/.test(params.get("through") || "") ? params.get("through")! : "",
      };
      setFilters(next);
      applyFilters(next, false);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
    // applyFilters is re-created per render but only reads its args
    // and stable setters here; bind once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** Wave 28 one-click feed filters: set + apply in a single tap. */
  function quickFilter(patch: Partial<typeof emptyFilters>) {
    const next = { ...emptyFilters, page: filters.page, agent: filters.agent, ...patch };
    setFilters(next);
    applyFilters(next);
  }

  async function acknowledgeAll() {
    const ids = currentAlerts.map((entry) => entry.id);
    if (!ids.length) return;
    const snapshot = alerts;
    setAlerts((cur) => cur.filter((entry) => !ids.includes(entry.id)));
    setAcknowledging("all");
    setError("");
    try {
      await apiPostJson("/operations/alerts/acknowledge-all", { alert_ids: ids });
      setNotice(`${ids.length} alert${ids.length === 1 ? "" : "s"} acknowledged.`);
      void load();
    } catch (cause) {
      setAlerts(snapshot);
      setError(cause instanceof Error ? cause.message : "Could not acknowledge alerts.");
    } finally {
      setAcknowledging(null);
    }
  }

  async function exportCsv() {
    setExporting(true);
    setError("");
    try {
      const params = new URLSearchParams(dateRange(from, through, zone));
      for (const [key, value] of new URLSearchParams(scopeQuery)) params.set(key, value);
      if (reportStatus) params.set("status", reportStatus);
      params.set("include_metadata", "true");
      const response = await fetch("/api/backend/operations/export.csv?" + params, { cache: "no-store", signal: AbortSignal.timeout(60000) })
        .catch((cause: unknown) => { throw friendlyNetworkError(cause); });
      if (!response.ok) throw new Error(friendlyApiError(response.status, await response.text().catch(() => "")));
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "social-manager-posts.csv";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("CSV downloaded.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not export performance.");
    } finally {
      setExporting(false);
    }
  }

  function applyFilters(override?: typeof emptyFilters, pushUrl = true) {
    const active = override ?? filters;
    if (pushUrl) {
      writeUrlParams({
        status: active.status || null, kind: active.kind || null,
        page: active.page || null, agent: active.agent || null,
        from: active.from || null, through: active.through || null,
      });
    }
    setError("");
    try {
      const scope = new URLSearchParams();
      if (active.page) scope.set("page_id", active.page);
      if (active.agent) scope.set("agent_id", active.agent);
      const query = new URLSearchParams(scope);
      if (active.kind) query.set("kind", active.kind);
      if (active.status) query.set("status", active.status);
      for (const [key, value] of Object.entries(dateRange(active.from, active.through, zone))) {
        query.set(key, value);
      }
      setOffset(0);
      setScopeQuery(scope.toString());
      setActivityQuery(query.toString());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Check the activity date range.");
    }
  }

  const currentAlerts = alerts.filter((entry) => !entry.acknowledged);
  // Server-paginated (no total count), so sorting is honestly scoped to
  // the loaded page and labelled that way.
  const sortedItems = sortRows(items, (entry) => {
    if (pageSort === "status") return entry.status;
    if (pageSort === "kind") return entry.kind;
    if (pageSort === "label") return entry.label;
    return entry.created_at;
  }, pageSort === "oldest" ? "asc" : pageSort === "newest" ? "desc" : "asc");
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-muted">
          Times shown in {zone}.
          {lastUpdated ? ` Updated ${formatWhen(lastUpdated.toISOString(), zone)}.` : ""}
          {autoRefresh ? " Refreshes every 15 seconds while this tab is visible." : ""}
        </p>
        <span className="flex flex-wrap items-center gap-2">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={autoRefresh}
              onChange={(event) => {
                setAutoRefresh(event.target.checked);
                writePref("agentic:activity:auto-refresh", event.target.checked);
              }} />
            Auto-refresh
          </label>
          <button className="action min-h-11" disabled={loading} onClick={() => void load()}>
            {loading ? "Refreshing…" : "Refresh"}
          </button>
        </span>
      </div>
      {error ? <p role="alert" className="panel text-sm text-danger">{error}{" "}
        <button type="button" className="underline" onClick={() => void load()}>Try again</button></p> : null}
      {dropped > 0 ? <p role="alert" className="panel text-sm text-warning">
        {droppedNote(dropped, "activity record")}{" "}
        <button type="button" className="underline" onClick={() => void load()}>Try again</button></p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      <div role="group" aria-label="Quick activity filters" className="flex flex-wrap gap-1">
        {([
          ["All activity", {}],
          ["Failures", { status: "failed" }],
          ["Overdue", { status: "overdue" }],
          ["Posts", { kind: "post" }],
          ["Replies", { kind: "reply" }],
          ["Generation", { kind: "job" }],
          ["Page connection", { kind: "credential" }],
        ] as [string, Partial<typeof emptyFilters>][]).map(([label, patch]) => {
          const active = (patch.status ?? "") === filters.status && (patch.kind ?? "") === filters.kind && !filters.from && !filters.through;
          return (
            <button key={label} type="button" aria-pressed={active}
              className={`action min-h-11 ${active ? "action-primary" : ""}`}
              onClick={() => quickFilter(patch)}>{label}</button>
          );
        })}
      </div>
      <label className="block text-sm">Search activity and deliveries
        <input type="search" className="field mt-1 min-h-11 w-full" value={search}
          onChange={(event) => setSearch(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") setSearch(""); }}
          placeholder="Post, Page, agent, failure, reply… (Esc clears)" />
        <span className="mt-1 block text-xs text-muted">
          Searches labels, details, statuses, agents and Pages across the whole log, not just this page.
        </span>
      </label>
      <form className="panel space-y-3" aria-labelledby="activity-filters-heading" onSubmit={(event) => {
        event.preventDefault();
        applyFilters();
      }}>
        <h2 id="activity-filters-heading" className="font-semibold">Activity filters</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <SearchableSelect label="Page" value={filters.page} allowEmptyLabel="All Pages"
            options={options.pages.map((option) => ({ value: String(option.id), label: option.name }))}
            onChange={(page) => setFilters({ ...filters, page, agent: "" })} />
          <SearchableSelect label="Agent" value={filters.agent} allowEmptyLabel="All agents"
            options={options.agents.filter((option) => !filters.page || String(option.page_id) === filters.page)
              .map((option) => ({ value: String(option.id), label: option.name }))}
            onChange={(agent) => setFilters({ ...filters, agent })} />
          <label className="text-sm">Event type
            <select className="field mt-1" value={filters.kind} onChange={(event) => setFilters({ ...filters, kind: event.target.value })}>
              <option value="">All events</option>
              {Object.entries(eventTypes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <SearchableSelect label="Status" value={filters.status} allowEmptyLabel="All statuses"
            options={statuses.map((status) => ({ value: status, label: status.replaceAll("_", " ") }))}
            onChange={(status) => setFilters({ ...filters, status })} />
          <label className="text-sm">Activity from<input className="field mt-1" type="date" value={filters.from}
            aria-invalid={Boolean(filters.from && filters.through && filters.from > filters.through)}
            aria-describedby={filters.from && filters.through && filters.from > filters.through ? "activity-range-error" : undefined}
            onChange={(event) => setFilters({ ...filters, from: event.target.value })} /></label>
          <label className="text-sm">Activity through<input className="field mt-1" type="date" value={filters.through}
            aria-invalid={Boolean(filters.from && filters.through && filters.from > filters.through)}
            aria-describedby={filters.from && filters.through && filters.from > filters.through ? "activity-range-error" : undefined}
            onChange={(event) => setFilters({ ...filters, through: event.target.value })} /></label>
        </div>
        <DateRangePresets from={filters.from} through={filters.through}
          onPick={(from, through) => setFilters({ ...filters, from, through })} />
        <FieldError id="activity-range-error"
          error={filters.from && filters.through && filters.from > filters.through
            ? "“Activity from” is after “Activity through” — swap them or pick a shortcut above." : null} />
        <div className="flex flex-wrap gap-2">
          <button className="action action-primary"
            disabled={Boolean(filters.from && filters.through && filters.from > filters.through)}>Apply filters</button>
          <button className="action" type="button" onClick={() => {
            setFilters(emptyFilters);
            setActivityQuery("");
            setScopeQuery("");
            setOffset(0);
            setError("");
            writeUrlParams({ status: null, kind: null, page: null, agent: null, from: null, through: null });
          }}>Clear filters</button>
        </div>
        <p className="text-xs text-muted">Recommendations and exports use the selected Page and agent.</p>
      </form>
      <section aria-labelledby="alerts-heading" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="alerts-heading" className="text-lg font-semibold">
            Needs attention{alertTotal ? ` (${alertTotal})` : ""}
          </h2>
          {currentAlerts.length > 1 ? (
            <button type="button" className="action min-h-11" disabled={acknowledging !== null}
              onClick={() => void acknowledgeAll()}>
              {acknowledging === "all" ? "Acknowledging…" : `Acknowledge all ${currentAlerts.length}`}
            </button>
          ) : null}
        </div>
        {alertTotal !== null && alertTotal > currentAlerts.length && currentAlerts.length ? (
          <p className="text-xs text-muted" role="status">
            {showingLabel(currentAlerts.length, alertTotal, "alert")} — acknowledge or fix these to reveal the rest.
          </p>
        ) : null}
        {currentAlerts.length ? currentAlerts.map((entry) => (
          <EventCard key={entry.id} entry={entry} zone={zone} action={
            <button className="action" disabled={acknowledging !== null} onClick={() => void acknowledge(entry.id)}>Acknowledge alert</button>
          } />
        )) : loading ? <ListSkeleton label="Loading alerts…" rows={2} /> : <EmptyState compact icon="check" title="All clear" message="No unacknowledged alerts. Failures and delivery problems will show up here." />}
      </section>
      <section aria-labelledby="activity-heading" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 id="activity-heading" className="text-lg font-semibold">Recent activity</h2>
          <div className="flex flex-wrap gap-3">
            <label className="text-xs text-muted">Sort this page
              <select className="field mt-1 min-h-11" value={pageSort}
                onChange={(event) => setPageSort(event.target.value)}>
                <option value="newest">Newest first</option>
                <option value="oldest">Oldest first</option>
                <option value="status">Status A–Z</option>
                <option value="kind">Event type A–Z</option>
                <option value="label">Label A–Z</option>
              </select>
            </label>
            <label className="text-xs text-muted">Per page
              <select className="field mt-1 min-h-11" value={pageSize}
                onChange={(event) => {
                  const size = Number(event.target.value);
                  setPageSize(size);
                  writePref("agentic:activity:page-size", size);
                  setOffset(0);
                }}>
                {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
              </select>
            </label>
          </div>
        </div>
        {items.length ? (
          <p className="text-xs text-muted" role="status">
            {showingLabel(items.length, activityTotal, "event")}
            {debouncedSearch ? ` matching “${debouncedSearch}”` : ""}
          </p>
        ) : null}
        {items.length ? <ol className="cv-list space-y-3">
          {sortedItems.map((entry) => <li key={entry.id}><EventCard entry={entry} zone={zone} /></li>)}
        </ol> : loading ? <ListSkeleton label="Loading activity…" /> : debouncedSearch
            ? <EmptyState icon="activity" title="No matches" message={`Nothing in the activity log matches “${debouncedSearch}” with these filters.`} />
            : <EmptyState icon="activity" title="No activity yet" message="Posts, replies and deliveries will be recorded here once an agent starts running." ctaHref="/agents" ctaLabel="View agents" />}
        <div className="flex justify-between gap-3">
          <button className="action" disabled={!offset || loading} onClick={() => setOffset(Math.max(0, offset - pageSize))}>Previous</button>
          <span className="self-center text-xs text-muted">Page {offset / pageSize + 1}</span>
          <button className="action" disabled={items.length < pageSize || loading} onClick={() => setOffset(offset + pageSize)}>Next</button>
        </div>
      </section>
      <JobsPanel zone={zone} />
      <section className="space-y-3" aria-labelledby="recommendations-heading">
        <h2 className="text-lg font-semibold" id="recommendations-heading">Content recommendations</h2>
        {recommendations.length ? <div className="grid gap-3 sm:grid-cols-2">
          {recommendations.map((item) => (
            <article className="panel" key={item.content_type}>
              <h3 className="font-medium">{item.content_type.replaceAll("_", " ")}</h3>
              <p className="mt-2 text-sm text-muted">{item.recommendation}</p>
              <p className="mt-2 text-xs text-muted-2">{item.sample_size} measured posts in the past {recommendationDays} days · {(item.avg_engagement_rate * 100).toFixed(2)}% average engagement</p>
            </article>
          ))}
        </div> : <EmptyState compact icon="chart" title="Not enough data yet" message={`Recommendations need three measured posts per format in the past ${recommendationDays} days.`} />}
      </section>
      <form className="panel space-y-3" aria-labelledby="export-heading" onSubmit={(event) => {
        event.preventDefault();
        void exportCsv();
      }}>
        <h2 id="export-heading" className="font-semibold">Export performance</h2>
        <p className="text-xs text-muted">The CSV includes filters, times in {zone}, and definitions for the latest stored metrics. Engagement rate is stored as a ratio.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="text-sm">From date<input className="field mt-1" type="date" value={from}
            aria-invalid={Boolean(from && through && from > through)}
            aria-describedby={from && through && from > through ? "export-range-error" : undefined}
            onChange={(event) => setFrom(event.target.value)} /></label>
          <label className="text-sm">Through date<input className="field mt-1" type="date" value={through}
            aria-invalid={Boolean(from && through && from > through)}
            aria-describedby={from && through && from > through ? "export-range-error" : undefined}
            onChange={(event) => setThrough(event.target.value)} /></label>
          <label className="text-sm">Report post status
            <select className="field mt-1" value={reportStatus} onChange={(event) => setReportStatus(event.target.value)}>
              <option value="">All post statuses</option>
              {postStatuses.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
          </label>
        </div>
        <DateRangePresets from={from} through={through}
          onPick={(nextFrom, nextThrough) => { setFrom(nextFrom); setThrough(nextThrough); }} />
        <FieldError id="export-range-error"
          error={from && through && from > through ? "“From date” is after “Through date” — swap them or pick a shortcut above." : null} />
        <button className="action action-primary" disabled={exporting || Boolean(from && through && from > through)}>{exporting ? "Preparing CSV…" : "Download CSV"}</button>
      </form>
    </div>
  );
}
