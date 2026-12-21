"use client";

import { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { AgentControls } from "@/components/AgentControls";
import { CloneButton } from "@/components/CloneButton";
import { EmptyState } from "@/components/EmptyState";
import { useConfirm } from "@/components/FormKitConfirm";
import { apiPostJson } from "@/lib/api";
import { useUrlState, useUrlValueState, writeUrlParams } from "@/lib/url-state";
import type { AgentSummary } from "@/lib/agent-types";
import { bool, cleanRows, idNum, isRec, num } from "@/lib/api-shape";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type BulkResult = {
  succeeded: number;
  failed: number;
  results: { id: number; ok: boolean; name?: string; error?: string }[];
};

const FILTERS = [
  { key: "all", label: "All" },
  { key: "active", label: "Active" },
  { key: "paused", label: "Paused" },
] as const;

const SORTS = [
  { key: "name", label: "Name A–Z" },
  { key: "status", label: "Status (active first)" },
  { key: "frequency", label: "Most posts per day" },
] as const;
type AgentSort = (typeof SORTS)[number]["key"];

/**
 * Wave 28 agent list speed: search + status filter, and bulk
 * pause / start / clone for the selected agents in one call
 * (POST /agents/bulk, per-item results) instead of opening every
 * card. Start asks once for the whole selection; clones start
 * paused, so bulk clone can never double-post.
 */
export function AgentListClient({
  agents,
  pageNames,
  hasPages,
}: {
  agents: AgentSummary[];
  pageNames: Record<number, string>;
  hasPages: boolean;
}) {
  const [locale] = useLocale();
  const router = useRouter();
  const { ask, confirmElement } = useConfirm();
  // Wave 64: the whole list view is deep-linkable (?filter=&q=&sort=)
  // like Comments/Activity — copy-link and Back/Forward restore the
  // exact view; invalid values fall back and are scrubbed. Search
  // pushes debounced so typing does not flood history per keystroke.
  const [query, setQuery, setQueryLocal] = useUrlValueState(
    "q", (raw) => (raw.trim() ? raw.slice(0, 120) : null), "",
    { omitWhen: "", debounceMs: 400 });
  const [filter, setFilter, setFilterLocal] = useUrlState(
    "filter", FILTERS.map((f) => f.key), "all", { omitWhen: "all" });
  const [sort, setSort, setSortLocal] = useUrlState<AgentSort>(
    "sort", SORTS.map((s) => s.key), "name", { omitWhen: "name" });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const rows = agents.filter((a) => {
      if (filter !== "all" && a.status !== filter) return false;
      if (!q) return true;
      return [a.name, a.tone, a.description, pageNames[a.page_id] ?? ""]
        .join(" ").toLowerCase().includes(q);
    });
    const byName = (a: AgentSummary, b: AgentSummary) =>
      a.name.localeCompare(b.name) || a.id - b.id;
    return rows.sort((a, b) =>
      sort === "status"
        ? Number(b.status === "active") - Number(a.status === "active") || byName(a, b)
        : sort === "frequency"
          ? b.posting_frequency - a.posting_frequency || byName(a, b)
          : byName(a, b));
  }, [agents, filter, query, sort, pageNames]);

  const selectedVisible = visible.filter((a) => selected.has(a.id));
  const counts = useMemo(() => ({
    all: agents.length,
    active: agents.filter((a) => a.status === "active").length,
    paused: agents.filter((a) => a.status !== "active").length,
  }), [agents]);

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  async function bulk(action: "pause" | "start" | "clone") {
    const ids = selectedVisible.map((a) => a.id);
    if (!ids.length || busy) return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      const raw: unknown = await apiPostJson("/agents/bulk", { action, agent_ids: ids });
      // Wave 69 (Wave 66 residual): whole bulk payload wrong =
      // honest unconfirmed error; bad result rows drop, counts
      // fall back to the rows actually reported.
      if (!isRec(raw) || !Array.isArray(raw.results)) {
        throw new Error(td(locale, "agentsBulkUnconfirmed", "That bulk action could not be confirmed — refresh the list to see the current state before retrying."));
      }
      const cleaned = cleanRows(raw.results, (row) => {
        const rowId = idNum(row.id);
        return rowId === null ? null : {
          id: rowId, ok: bool(row.ok),
          name: typeof row.name === "string" ? row.name.slice(0, 200) : undefined,
          error: typeof row.error === "string" ? row.error.slice(0, 500) : undefined,
        };
      }, (row) => row.id);
      const res: BulkResult = {
        succeeded: num(raw.succeeded, cleaned.rows.filter((r) => r.ok).length),
        failed: num(raw.failed, cleaned.rows.filter((r) => !r.ok).length),
        results: cleaned.rows,
      };
      setNotice((action === "pause" ? td(locale, "agentsBulkPaused", "{count} agents paused.", { count: String(res.succeeded) }) : action === "start" ? td(locale, "agentsBulkStarted", "{count} agents started.", { count: String(res.succeeded) }) : td(locale, "agentsBulkCloned", "{count} agents cloned (copies start paused).", { count: String(res.succeeded) }))
        + (cleaned.dropped > 0
          ? " " + td(locale, "agentsBulkDropped", "{count} results could not be shown — refresh to confirm every agent.", { count: String(cleaned.dropped) })
          : ""));
      const failures = res.results.filter((r) => !r.ok);
      if (failures.length) {
        setError(failures.map((r) => `${r.name ?? td(locale, "agentHash", "Agent #{id}", { id: String(r.id) })}: ${r.error ?? td(locale, "failedWord", "failed")}`).join(" · "));
      }
      setSelected(new Set(failures.map((r) => r.id)));
      router.refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "agentsBulkFailed", "That bulk action failed. Nothing was changed — try again."));
    } finally {
      setBusy(false);
    }
  }

  function confirmBulk(action: "start" | "clone") {
    const n = selectedVisible.length;
    ask({
      title: action === "start" ? td(locale, "startAgentsQ", "Start {count} agents?", { count: String(n) }) : td(locale, "cloneAgentsQ", "Clone {count} agents?", { count: String(n) }),
      body: action === "start"
        ? td(locale, "startAgentsBody", "Reviewed configuration and daily limits will be used, and approved content can publish to Facebook. Agents that are not ready are reported and left paused.")
        : td(locale, "cloneAgentsBody", "Each copy gets the full configuration and starts paused, so nothing posts twice."),
      confirmLabel: action === "start" ? td(locale, "startSelected", "Start selected") : td(locale, "cloneSelected", "Clone selected"),
      onConfirm: () => void bulk(action),
    });
  }

  if (!agents.length) {
    return (
      <EmptyState icon="agent" title={td(locale, "noAgentsYet", "No agents yet")}
        message={td(locale, "noAgentsBody", "An agent is the worker that runs one connected Page — drafting, scheduling, replying. Connect a Page, then create your first agent.")}
        ctaHref={hasPages ? "/agents/new" : "/pages/connect"}
        ctaLabel={hasPages ? td(locale, "createAgent", "Create agent") : td(locale, "connectAPage", "Connect a Page")} />
    );
  }

  return (
    <div className="space-y-4">
      {confirmElement}
      <div className="flex flex-wrap items-center gap-2">
        <label className="min-w-0 basis-full text-sm sm:basis-auto sm:flex-1 sm:max-w-xs">
          <span className="sr-only">{td(locale, "searchAgents", "Search agents")}</span>
          <input className="field" type="search" value={query} placeholder={td(locale, "searchAgentsPh", "Search agents…")}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setQuery("", { immediate: true }); }} />
        </label>
        <div role="group" aria-label={td(locale, "filterAgentsStatus", "Filter agents by status")} className="flex flex-wrap gap-1">
          {FILTERS.map((f) => (
            <button key={f.key} type="button" aria-pressed={filter === f.key}
              className={`action min-h-11 ${filter === f.key ? "action-primary" : ""}`}
              onClick={() => setFilter(f.key)}>
              {f.key === "all" ? td(locale, "filterAll", "All") : f.key === "active" ? td(locale, "filterActive", "Active") : td(locale, "filterPaused", "Paused")} ({counts[f.key]})
            </button>
          ))}
        </div>
        <label className="text-sm">
          <span className="sr-only">{td(locale, "sortAgents", "Sort agents")}</span>
          <select className="field min-h-11" value={sort} aria-label={td(locale, "sortAgents", "Sort agents")}
            onChange={(e) => setSort(e.target.value as AgentSort)}>
            {SORTS.map((s) => <option key={s.key} value={s.key}>{s.key === "name" ? td(locale, "sortName", "Name A–Z") : s.key === "status" ? td(locale, "sortStatus", "Status (active first)") : td(locale, "sortFrequency", "Most posts per day")}</option>)}
          </select>
        </label>
      </div>

      <div className="panel flex flex-wrap items-center gap-2" aria-label={td(locale, "bulkAgentActions", "Bulk agent actions")}>
        <span className="text-sm text-muted" role="status">
          {td(locale, "shownSelected", "{selected} of {shown} shown selected", { selected: String(selectedVisible.length), shown: String(visible.length) })}
        </span>
        <button type="button" className="action min-h-11" disabled={busy || !visible.length}
          onClick={() => setSelected(new Set(visible.map((a) => a.id)))}>
          {td(locale, "selectAllShown", "Select all shown")}
        </button>
        <button type="button" className="action min-h-11" disabled={busy || !selected.size}
          onClick={() => setSelected(new Set())}>
          {td(locale, "clearWord", "Clear")}
        </button>
        <span className="flex flex-wrap gap-2 sm:ml-auto">
          <button type="button" className="action min-h-11" disabled={busy || !selectedVisible.length}
            onClick={() => void bulk("pause")}>
            {busy ? td(locale, "working", "Working…") : td(locale, "pauseSelected", "Pause selected")}
          </button>
          <button type="button" className="action action-primary min-h-11" disabled={busy || !selectedVisible.length}
            onClick={() => confirmBulk("start")}>
            {td(locale, "startSelected", "Start selected")}
          </button>
          <button type="button" className="action min-h-11" disabled={busy || !selectedVisible.length}
            onClick={() => confirmBulk("clone")}>
            {td(locale, "cloneSelected", "Clone selected")}
          </button>
        </span>
      </div>
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? <p role="alert" className="break-words text-sm text-danger">{error}</p> : null}

      {visible.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {visible.map((a) => (
            <article className="panel space-y-4" key={a.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 items-start gap-3">
                  {/* Wave 117: 44px tap target around the 20px box. */}
                  <label className="flex min-h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center">
                    <input type="checkbox" className="h-5 w-5 shrink-0"
                      checked={selected.has(a.id)} onChange={() => toggle(a.id)}
                      aria-label={td(locale, "selectAgentBulk", "Select {name} for bulk actions", { name: a.name })} />
                  </label>
                  <div className="min-w-0">
                    <h2 className="break-words text-lg font-semibold">{a.name}</h2>
                    <p className="mt-1 text-sm text-muted">{pageNames[a.page_id] || td(locale, "pageHash", "Page #{id}", { id: String(a.page_id) })}</p>
                  </div>
                </div>
                <span className="status-pill capitalize">{a.status === "active" ? td(locale, "filterActive", "Active") : a.status === "paused" ? td(locale, "filterPaused", "Paused") : a.status}</span>
              </div>
              <p className="break-words text-sm text-foreground/70">{a.description || a.personality}</p>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div><dt className="text-xs text-muted">{td(locale, "postingWord", "Posting")}</dt><dd>{td(locale, "perDay", "{count} per day", { count: String(a.posting_frequency) })}</dd></div>
                <div><dt className="text-xs text-muted">{td(locale, "publishingMode", "Publishing mode")}</dt><dd>{a.guardrails?.preview_mode ? td(locale, "reviewBeforePublishing", "Review before publishing") : td(locale, "automaticPublishing", "Automatic publishing")}</dd></div>
                <div><dt className="text-xs text-muted">{td(locale, "toneWord", "Tone")}</dt><dd className="break-words">{a.tone}</dd></div>
                <div><dt className="text-xs text-muted">{td(locale, "autoReplies", "Auto replies")}</dt><dd>{a.auto_reply_enabled ? td(locale, "enabledWord", "Enabled") : td(locale, "disabledWord", "Disabled")}</dd></div>
              </dl>
              <span className="flex flex-wrap items-center gap-2">
                <AgentControls agentId={a.id} status={a.status} previewMode={Boolean(a.guardrails?.preview_mode)} />
                <CloneButton kind="agents" id={a.id} name={a.name} />
              </span>
            </article>
          ))}
        </div>
      ) : (
        <EmptyState compact icon="agent" title={td(locale, "noAgentsMatch", "No agents match")}
          message={td(locale, "noAgentsMatchBody", "Try a different search or status filter.")}
          ctaLabel={td(locale, "showAllAgents", "Show all agents")}
          ctaOnClick={() => {
            // One history entry for the whole reset, not one per param.
            setQueryLocal(""); setFilterLocal("all"); setSortLocal("name");
            writeUrlParams({ q: null, filter: null, sort: null });
          }} />
      )}
    </div>
  );
}
