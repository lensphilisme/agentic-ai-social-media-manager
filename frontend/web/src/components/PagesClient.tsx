"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";

import { DisconnectPageButton } from "@/components/DisconnectPageButton";
import { readUrlParam, useUrlState } from "@/lib/url-state";
import { PageLanguageSelect } from "@/components/PageLanguageSelect";
import { apiPostJson } from "@/lib/api";
import { asArr, idNum, isRec, num, str } from "@/lib/api-shape";
import { formatWhen, DEFAULT_TIMEZONE } from "@/lib/display-time";
import {
  bulkSettingsBody, bulkSettingsSummary, connectionLabel, connectionStatus,
  instagramLine, LANGUAGE_OPTIONS, pageMatchesFilter, pageMatchesSearch,
  pageSummary, reconnectHref, sortPages,
  type BulkSettingsChoice, type PageFilter, type PageLike, type PageSort,
} from "@/lib/page-ux";

export type PageConn = PageLike & { user_id: number; platform: string };
export type PageHealth = {
  page_id: number;
  score: number | null;
  status: string;
  summary: string;
  window_days: number;
  components: { key: string; label: string; score: number | null; status: string; detail: string }[];
};

function componentFix(key: string, page: PageConn): { href: string; label: string } {
  switch (key) {
    case "token_health":
      return { href: reconnectHref(page), label: "Reconnect Page" };
    case "recent_failures":
      return { href: "/activity?status=failed", label: "See failed deliveries" };
    case "cadence":
      return { href: "/agents", label: "Check agents" };
    case "engagement":
      return { href: "/analytics", label: "Open analytics" };
    default:
      return { href: "/activity", label: "See activity" };
  }
}

function healthBadge(page: PageConn) {
  const status = connectionStatus(page);
  if (status === "needs_reconnect") return <span className="status-pill font-medium text-danger">Needs reconnect</span>;
  if (status === "disconnected") return <span className="status-pill font-medium text-warning">Disconnected</span>;
  if (status === "connected") return <span className="status-pill font-medium text-success">Connected</span>;
  return <span className="status-pill text-muted">Connection status unknown</span>;
}

const FILTERS: { value: PageFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "connected", label: "Connected" },
  { value: "needs_reconnect", label: "Needs reconnect" },
  { value: "disconnected", label: "Disconnected" },
  { value: "instagram", label: "Instagram linked" },
  { value: "no_instagram", label: "No Instagram recorded" },
];

type TriState = "leave" | "on" | "off";
const tri = (value: TriState): boolean | undefined =>
  value === "leave" ? undefined : value === "on";

export function PagesClient({ initialPages, health }: {
  initialPages: PageConn[];
  health: PageHealth[];
}) {
  const [pages, setPages] = useState(initialPages);
  const [query, setQuery] = useState("");
  // Wave 60: ?filter= deep link + Back/Forward; "all" stays param-less.
  const [filter, setFilter, restoreFilter] = useUrlState<PageFilter>(
    "filter",
    ["all", "connected", "needs_reconnect", "disconnected", "instagram", "no_instagram"],
    "all", { omitWhen: "all" });
  const [sort, setSort] = useState<PageSort>("attention");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkLanguage, setBulkLanguage] = useState("__leave");
  const [bulkStory, setBulkStory] = useState<TriState>("leave");
  const [bulkShare, setBulkShare] = useState<TriState>("leave");
  const [bulkIg, setBulkIg] = useState<TriState>("leave");
  const [bulkBusy, setBulkBusy] = useState(false);
  const [bulkNote, setBulkNote] = useState("");
  const [bulkError, setBulkError] = useState("");

  // Wave 53: search/filter/sort used to reset on every navigation
  // (open Reconnect, come back, redo the filter). Restore them for
  // this tab session; selection stays unpersisted (stale picks are
  // worse than re-picking).
  const viewRestored = useRef(false);
  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem("agentic:pages-view") || "null");
      if (saved) {
        // Deferred like FormKit's autosave restore (no sync setState
        // in effect, no hydration mismatch).
        window.setTimeout(() => {
          if (typeof saved.query === "string") setQuery(saved.query);
          // Wave 60: an explicit ?filter= deep link wins over the
          // session-restored view; only restore when the URL is silent.
          if (!readUrlParam("filter") && FILTERS.some((f) => f.value === saved.filter)) restoreFilter(saved.filter);
          if (["attention", "name", "language"].includes(saved.sort)) setSort(saved.sort);
          viewRestored.current = true;
        }, 0);
        return;
      }
    } catch { /* private mode / corrupt: defaults stand */ }
    viewRestored.current = true;
  }, [restoreFilter]);
  useEffect(() => {
    if (!viewRestored.current) return; // never clobber a pending restore
    try {
      sessionStorage.setItem("agentic:pages-view", JSON.stringify({ query, filter, sort }));
    } catch { /* ignore */ }
  }, [query, filter, sort]);

  const healthByPage = useMemo(
    () => new Map(health.map((entry) => [entry.page_id, entry])), [health]);
  const summary = useMemo(() => pageSummary(pages), [pages]);
  const shown = useMemo(
    () => sortPages(pages.filter((p) => pageMatchesFilter(p, filter) && pageMatchesSearch(p, query)), sort),
    [pages, filter, query, sort]);

  const choice: BulkSettingsChoice = {
    language: bulkLanguage === "__leave" ? undefined : bulkLanguage,
    storyEnabled: tri(bulkStory),
    storyShareAll: tri(bulkShare),
    instagramCrosspost: tri(bulkIg),
  };
  const bulkBody = bulkSettingsBody([...selected], choice);

  function toggle(id: number, checked: boolean) {
    setSelected((current) => {
      const next = new Set(current);
      if (checked) next.add(id); else next.delete(id);
      return next;
    });
  }

  async function applyBulk() {
    if (!bulkBody || bulkBusy) return;
    setBulkBusy(true);
    setBulkNote("");
    setBulkError("");
    try {
      const raw = await apiPostJson<unknown>("/pages/bulk-settings", bulkBody);
      const out = isRec(raw) ? raw : {};
      const results = asArr(out.results)
        .filter((r): r is Record<string, unknown> => isRec(r) && idNum(r.page_id) !== null)
        .map((r) => ({
          page_id: idNum(r.page_id) as number,
          ok: r.ok === true,
          detail: str(r.detail, "failed", 300),
        }));
      const result = {
        results,
        updated: Math.max(0, num(out.updated, results.filter((r) => r.ok).length)),
        agents_updated: Math.max(0, num(out.agents_updated, 0)),
      };
      const failed = result.results.filter((r) => !r.ok);
      if (choice.language !== undefined) {
        const okIds = new Set(result.results.filter((r) => r.ok).map((r) => r.page_id));
        setPages((current) => current.map((p) =>
          okIds.has(p.id) ? { ...p, caption_language: choice.language || null } : p));
      }
      setBulkNote(bulkSettingsSummary(choice, result.updated, result.agents_updated));
      if (failed.length) {
        setBulkError(`${failed.length} Page${failed.length === 1 ? "" : "s"} could not be updated (${failed.map((f) => `#${f.page_id}: ${f.detail}`).join("; ")}).`);
      }
    } catch (e) {
      setBulkError(e instanceof Error ? e.message : "Bulk settings could not be applied. Nothing was changed.");
    } finally {
      setBulkBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <p role="status" className="text-sm text-muted">
        {summary.total} Facebook {summary.total === 1 ? "Page" : "Pages"}
        {summary.connected ? ` · ${summary.connected} connected` : ""}
        {summary.needsReconnect ? ` · ${summary.needsReconnect} need${summary.needsReconnect === 1 ? "s" : ""} reconnecting` : ""}
        {summary.disconnected ? ` · ${summary.disconnected} disconnected` : ""}
        {` · Instagram linked on ${summary.instagramLinked}`}
      </p>

      <div className="panel space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-0 flex-1 text-sm">
            Search Pages
            <input
              className="field mt-1 min-h-11"
              type="search"
              value={query}
              placeholder="Name, Page ID, Instagram handle, language…"
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Escape") setQuery(""); }}
            />
          </label>
          <label className="text-sm">
            Sort
            <select className="field mt-1 min-h-11" value={sort} onChange={(e) => setSort(e.target.value as PageSort)}>
              <option value="attention">Needs attention first</option>
              <option value="name">Name</option>
              <option value="language">Caption language</option>
            </select>
          </label>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filter Pages">
          {FILTERS.map(({ value, label }) => {
            const count = pages.filter((p) => pageMatchesFilter(p, value)).length;
            return (
              <button
                key={value}
                type="button"
                className={`action min-h-11 ${filter === value ? "action-primary" : ""}`}
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
              >
                {label} ({count})
              </button>
            );
          })}
        </div>
        <p role="status" className="text-xs text-muted">
          Showing {shown.length} of {pages.length}. {selected.size} selected for bulk settings.
        </p>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="action min-h-11" disabled={!shown.length}
            onClick={() => setSelected(new Set(shown.map((p) => p.id)))}>
            Select shown
          </button>
          <button type="button" className="action min-h-11" disabled={!selected.size}
            onClick={() => setSelected(new Set())}>
            Clear selection
          </button>
          {summary.needsReconnect ? (
            <button type="button" className="action min-h-11"
              onClick={() => { setFilter("needs_reconnect"); }}>
              Show Pages to reconnect
            </button>
          ) : null}
        </div>

        <fieldset className="space-y-3" disabled={bulkBusy || !selected.size}>
          <legend className="text-sm font-medium">
            Bulk settings{selected.size ? ` for ${selected.size} selected Page${selected.size === 1 ? "" : "s"}` : " — select Pages first"}
          </legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-sm">
              Caption language
              <select className="field mt-1 min-h-11" value={bulkLanguage} onChange={(e) => setBulkLanguage(e.target.value)}>
                <option value="__leave">Leave unchanged</option>
                {LANGUAGE_OPTIONS.map((option) => (
                  <option key={option.value || "inherit"} value={option.value}>
                    {option.value ? option.label : "Use agent language (clear override)"}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm">
              Facebook Stories (agents feeding these Pages)
              <select className="field mt-1 min-h-11" value={bulkStory} onChange={(e) => setBulkStory(e.target.value as TriState)}>
                <option value="leave">Leave unchanged</option>
                <option value="on">Stories on</option>
                <option value="off">Stories off</option>
              </select>
            </label>
            <label className="text-sm">
              Share every post to Stories
              <select className="field mt-1 min-h-11" value={bulkShare} onChange={(e) => setBulkShare(e.target.value as TriState)}>
                <option value="leave">Leave unchanged</option>
                <option value="on">Share all posts (also turns Stories on)</option>
                <option value="off">Do not share all posts</option>
              </select>
            </label>
            <label className="text-sm">
              Instagram cross-post
              <select className="field mt-1 min-h-11" value={bulkIg} onChange={(e) => setBulkIg(e.target.value as TriState)}>
                <option value="leave">Leave unchanged</option>
                <option value="on">Cross-post to linked Instagram</option>
                <option value="off">Facebook only</option>
              </select>
            </label>
          </div>
          <p className="text-xs text-muted">
            Language is per Page. Story and Instagram defaults live on agents, so they apply to every
            agent feeding a selected Page — including an agent that also feeds a Page you did not select.
            Nothing publishes from this panel.
          </p>
          <button type="button" className="action action-primary min-h-11"
            disabled={!bulkBody || bulkBusy} onClick={() => void applyBulk()}>
            {bulkBusy ? "Applying…" : `Apply to ${selected.size} Page${selected.size === 1 ? "" : "s"}`}
          </button>
          {!selected.size ? <p className="text-xs text-muted">Select at least one Page to apply bulk settings.</p>
            : !bulkBody ? <p className="text-xs text-muted">Choose at least one setting above (not “Leave unchanged”).</p> : null}
        </fieldset>
        {bulkNote ? <p role="status" className="break-words text-sm text-success">{bulkNote}</p> : null}
        {bulkError ? <p role="alert" className="break-words text-sm text-danger">{bulkError}</p> : null}
      </div>

      {shown.length ? (
        <ul className="grid gap-4 md:grid-cols-2">
          {shown.map((page) => {
            const status = connectionStatus(page);
            const entry = healthByPage.get(page.id);
            return (
              <li key={page.id} className="panel min-w-0">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <label className="flex min-h-11 min-w-0 cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      className="h-5 w-5 shrink-0"
                      checked={selected.has(page.id)}
                      aria-label={`Select ${page.page_name || page.page_id} for bulk settings`}
                      onChange={(e) => toggle(page.id, e.target.checked)}
                    />
                    <h2 className="min-w-0 break-words text-base font-medium">{page.page_name || "Unnamed Page"}</h2>
                  </label>
                  {healthBadge(page)}
                </div>
                <p className="mt-2 break-all text-sm text-muted">Facebook Page ID {page.page_id}</p>
                <p className="mt-1 break-words text-sm text-muted">{instagramLine(page)}</p>
                {status === "needs_reconnect" ? (
                  <div className="mt-3 space-y-3">
                    <p role="alert" className="break-words text-sm text-danger">
                      Facebook rejected this Page&apos;s access{page.credential_issue_at ? ` on ${formatWhen(page.credential_issue_at, DEFAULT_TIMEZONE)}` : ""}.
                      Posting, Instagram cross-post and comment sync are paused for it until you reconnect — your agents and drafts stay linked.
                    </p>
                    <Link href={reconnectHref(page)} className="action action-primary min-h-11">Reconnect this Page</Link>
                  </div>
                ) : status === "disconnected" ? (
                  <div className="mt-3 space-y-3">
                    <p role="status" className="break-words text-sm text-muted">
                      This Page is disconnected: its stored token was deleted, its agents were paused and
                      queued posts were cancelled. Reconnect to resume — agents and drafts stay linked.
                    </p>
                    <Link href={reconnectHref(page)} className="action action-primary min-h-11">Reconnect this Page</Link>
                  </div>
                ) : status === "connected" ? (
                  <p className="mt-2 text-xs text-muted">
                    Access token stored encrypted on the server and never shown here.
                    “Connected” means no rejection is recorded — it is not a live check with Meta.
                  </p>
                ) : (
                  <p className="mt-2 text-xs text-muted">
                    {connectionLabel(page)} — reconnecting refreshes its saved credentials.
                  </p>
                )}
                <section aria-label="Page health" className="mt-4 rounded-xl border border-stroke bg-inset p-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="text-sm font-medium">Page health</h3>
                    {entry && entry.score != null ? (
                      <p className="text-sm">
                        <span className="text-xl font-semibold">{Math.round(entry.score)}</span>
                        <span className="text-muted"> / 100 · {entry.status.replace("_", " ")} · last {entry.window_days} days</span>
                      </p>
                    ) : (
                      <p className="text-sm text-muted">Insufficient data</p>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-muted">
                    {entry?.summary ?? "Not enough measured data yet to score this Page honestly."}
                  </p>
                  {entry ? (
                    <ul className="mt-2 space-y-2">
                      {entry.components.map((component) => {
                        const weak = component.score == null || component.score < 70;
                        const fix = componentFix(component.key, page);
                        return (
                          <li key={component.key} className="text-xs text-muted">
                            <span className="flex flex-wrap items-center justify-between gap-2">
                              <span>{component.label}</span>
                              <span className="flex items-center gap-2">
                                <span>{component.score != null ? `${Math.round(component.score)} / 100` : "insufficient data"}</span>
                                {weak ? (
                                  <Link href={fix.href} className="inline-flex min-h-11 items-center font-medium underline underline-offset-2">
                                    {fix.label}
                                  </Link>
                                ) : null}
                              </span>
                            </span>
                            {weak && component.detail ? (
                              <span className="mt-0.5 block break-words">{component.detail}</span>
                            ) : null}
                          </li>
                        );
                      })}
                    </ul>
                  ) : null}
                </section>
                <PageLanguageSelect
                  key={`${page.id}-${page.caption_language ?? ""}`}
                  pageId={page.id}
                  initial={page.caption_language}
                  onSaved={(language) => setPages((current) =>
                    current.map((p) => (p.id === page.id ? { ...p, caption_language: language } : p)))}
                />
                {status !== "disconnected" ? (
                  <DisconnectPageButton pageId={page.id} pageName={page.page_name || "this Page"} />
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <div className="panel space-y-3">
          <p role="status" className="text-sm text-muted">No Pages match this search and filter.</p>
          <button type="button" className="action min-h-11"
            onClick={() => { setQuery(""); setFilter("all"); }}>
            Show all Pages
          </button>
        </div>
      )}
    </div>
  );
}
