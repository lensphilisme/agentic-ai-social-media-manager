"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { EmptyState } from "@/components/EmptyState";

export type EngagementTask = {
  id: number;
  user_id: number;
  agent_id: number;
  platform: string;
  action_type: string;
  target_url: string;
  target_label?: string | null;
  status: string;
  priority: number;
  suggested_text?: string | null;
  approved_text?: string | null;
  scheduled_at?: string | null;
  attempt_count: number;
  last_error?: string | null;
  last_attempt_at?: string | null;
  next_retry_at?: string | null;
  created_at: string;
};

const priorityLabels = ["Low", "Normal", "High", "Urgent"];
const statusHelp: Record<string, string> = {
  proposed: "Waiting for your approval",
  approved: "Ready — open the target and do it in Facebook",
  failed: "Last attempt failed — retry when ready",
  done: "Completed",
  skipped: "Skipped",
};
const openStatuses = new Set(["proposed", "approved", "failed"]);

function when(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function EngagementQueueClient({ agents }: { agents: { id: number; name: string }[] }) {
  const [tasks, setTasks] = useState<EngagementTask[]>([]);
  const [nextDue, setNextDue] = useState<EngagementTask | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [sort, setSort] = useState("priority");
  const [status, setStatus] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [agentFilter, setAgentFilter] = useState("");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkPriority, setBulkPriority] = useState(2);
  const [busy, setBusy] = useState(false);
  const [failDrafts, setFailDrafts] = useState<Record<number, string>>({});

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ user_id: "1", sort, limit: "200" });
      if (status) params.set("status", status);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (agentFilter) params.set("agent_id", agentFilter);
      if (query) params.set("q", query);
      const [rows, due] = await Promise.all([
        apiGetJson<EngagementTask[]>("/engagement/tasks?" + params, { signal }),
        apiGetJson<EngagementTask | null>("/engagement/tasks/next-due?user_id=1", { signal }).catch(() => null),
      ]);
      if (!signal?.aborted) {
        setTasks(rows);
        setNextDue(due);
        setSelected(new Set());
      }
    } catch (cause) {
      if (!signal?.aborted) setError(cause instanceof Error ? cause.message : "Could not load the queue.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [sort, status, priorityFilter, agentFilter, query]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => { window.clearTimeout(kickoff); request.abort(); };
  }, [refresh]);

  async function run(label: string, fn: () => Promise<string>) {
    if (busy) return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      setNotice(await fn());
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : label + " failed.");
    } finally { setBusy(false); }
  }

  const bulk = (action: string) => run("Bulk action", async () => {
    // The backend caps task_ids at 100 per request and the queue can
    // hold up to 200 selected tasks, so send sequential batches of at
    // most 100 and aggregate. A batch that throws stops the rest: the
    // notice reports what landed and what was not confirmed, never a
    // blanket success.
    const ids = [...selected];
    const BATCH_SIZE = 100;
    let changed = 0;
    let failed = 0;
    let processed = 0;
    const failures: string[] = [];
    let batchError = "";
    for (let offset = 0; offset < ids.length; offset += BATCH_SIZE) {
      const batch = ids.slice(offset, offset + BATCH_SIZE);
      try {
        const out = await apiPostJson<{ changed: number; failed: number; results: { task_id: number; ok: boolean; detail: string }[] }>(
          "/engagement/tasks/bulk",
          { task_ids: batch, action, priority: action === "priority" ? bulkPriority : null });
        changed += out.changed;
        failed += out.failed;
        processed += batch.length;
        failures.push(...out.results.filter((r) => !r.ok).map((r) => "#" + r.task_id + ": " + r.detail));
      } catch (cause) {
        batchError = cause instanceof Error ? cause.message : "Bulk action failed.";
        break;
      }
    }
    const unconfirmed = ids.length - processed;
    return changed + " of " + ids.length + " updated" +
      (failed ? ", " + failed + " could not change — " + failures.join(" · ") : "") +
      (unconfirmed
        ? ". " + unconfirmed + " of " + ids.length + " selected were not confirmed as updated because a batch failed: " +
          batchError + " The refreshed queue shows the current state — check it before retrying the rest"
        : "") + ".";
  });

  const selectable = tasks.filter((t) => openStatuses.has(t.status));
  const allSelected = selectable.length > 0 && selectable.every((t) => selected.has(t.id));
  const counts = tasks.reduce<Record<string, number>>((acc, t) => {
    acc[t.status] = (acc[t.status] || 0) + 1;
    return acc;
  }, {});

  const taskCard = (t: EngagementTask, highlight = false) => (
    <article key={t.id} className={"rounded-xl border p-4 " + (highlight ? "border-stroke bg-surface" : "border-stroke bg-inset")}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="break-words text-sm font-medium">
            {t.action_type.toUpperCase()}{t.target_label ? " · " + t.target_label : ""}
          </h3>
          <p className="mt-1 break-all text-xs text-muted">{t.target_url}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {openStatuses.has(t.status) ? (
            <label className="flex min-h-11 items-center gap-2 text-xs text-muted">
              <input type="checkbox" checked={selected.has(t.id)} aria-label={"Select task " + t.id}
                onChange={(e) => setSelected((prev) => {
                  const next = new Set(prev);
                  if (e.target.checked) next.add(t.id); else next.delete(t.id);
                  return next;
                })} />
              Select
            </label>
          ) : null}
          <span className="status-pill" title={statusHelp[t.status] || t.status}>{t.status}</span>
          <span className="status-pill">{priorityLabels[t.priority] || "Normal"} priority</span>
        </div>
      </div>
      <p className="mt-2 text-xs text-muted">
        #{t.id} · Agent #{t.agent_id}
        {t.scheduled_at ? " · due " + when(t.scheduled_at) : ""}
        {t.attempt_count ? " · " + t.attempt_count + " failed attempt(s)" : ""}
      </p>
      <p className="mt-1 text-xs text-muted">{statusHelp[t.status] || ""}</p>
      {t.status === "failed" && t.last_error ? (
        <p role="alert" className="mt-2 break-words text-sm text-danger">
          {t.last_error}{t.next_retry_at ? " Retry after " + when(t.next_retry_at) + ", or retry now." : ""}
        </p>
      ) : null}
      {t.suggested_text || t.approved_text ? (
        <div className="mt-3 whitespace-pre-wrap break-words rounded-lg border border-stroke bg-inset-2 p-3 text-sm">
          {t.approved_text || t.suggested_text}
        </div>
      ) : null}
      {openStatuses.has(t.status) ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <a href={t.target_url} target="_blank" rel="noreferrer" className="action">Open target</a>
          <button className="action" disabled={busy} onClick={() => void run("Generate text", async () => {
            await apiPostJson("/engagement/tasks/" + t.id + "/suggest-text", { regenerate: true });
            return "Comment draft generated for task #" + t.id + ".";
          })}>Generate comment</button>
          {t.status !== "approved" ? (
            <button className="action" disabled={busy} onClick={() => void run("Approve", async () => {
              await apiPostJson("/engagement/tasks/" + t.id + "/approve", {});
              return "Task #" + t.id + " approved and ready.";
            })}>Approve</button>
          ) : null}
          {t.status === "failed" ? (
            <button className="action action-primary" disabled={busy} onClick={() => void run("Retry", async () => {
              await apiPostJson("/engagement/tasks/" + t.id + "/retry", {});
              return "Task #" + t.id + " queued for retry now.";
            })}>Retry now</button>
          ) : null}
          <button className="action" disabled={busy} onClick={() => void run("Done", async () => {
            await apiPostJson("/engagement/tasks/" + t.id + "/complete", { status: "done" });
            return "Task #" + t.id + " marked done.";
          })}>Done</button>
          <button className="action" disabled={busy} onClick={() => void run("Skip", async () => {
            await apiPostJson("/engagement/tasks/" + t.id + "/complete", { status: "skipped" });
            return "Task #" + t.id + " skipped.";
          })}>Skip</button>
          <label className="flex items-center gap-2 text-xs text-muted">Priority
            <select className="field w-auto" value={t.priority} disabled={busy}
              onChange={(e) => void run("Priority", async () => {
                await apiPatchJson("/engagement/tasks/" + t.id, { priority: Number(e.target.value) });
                return "Task #" + t.id + " priority set to " + priorityLabels[Number(e.target.value)] + ".";
              })}>
              {priorityLabels.map((label, i) => <option key={label} value={i}>{label}</option>)}
            </select>
          </label>
        </div>
      ) : null}
      {t.status === "approved" || t.status === "proposed" ? (
        <div className="mt-3 flex flex-wrap gap-2">
          <label className="sr-only" htmlFor={"fail-" + t.id}>Why did task {t.id} fail?</label>
          <input id={"fail-" + t.id} className="field min-w-0 flex-1" placeholder="It failed because… (e.g. rate limited)"
            value={failDrafts[t.id] || ""} onChange={(e) => setFailDrafts({ ...failDrafts, [t.id]: e.target.value })} />
          <button className="action" disabled={busy || !(failDrafts[t.id] || "").trim()}
            onClick={() => void run("Mark failed", async () => {
              const out = await apiPostJson<EngagementTask>("/engagement/tasks/" + t.id + "/fail",
                { error: (failDrafts[t.id] || "").trim() });
              return "Task #" + t.id + " marked failed. Retry after " + when(out.next_retry_at) + " or use Retry now.";
            })}>Mark failed</button>
        </div>
      ) : null}
    </article>
  );

  return (
    <div className="space-y-4">
      {nextDue ? (
        <section aria-label="Next due task" className="space-y-2">
          <h2 className="text-sm font-medium text-muted">Next due — do this one first</h2>
          {taskCard(nextDue, true)}
        </section>
      ) : null}

      <div className="flex flex-wrap gap-2" aria-label="Queue summary">
        {["failed", "approved", "proposed", "done", "skipped"].map((s) => (
          <span key={s} className="status-pill">{s}: {counts[s] || 0}</span>
        ))}
        <button className="action" disabled={loading} onClick={() => void refresh()}>Refresh</button>
      </div>

      <form className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]" onSubmit={(e) => {
        e.preventDefault(); setQuery(search);
      }}>
        <label className="sr-only" htmlFor="engagement-query">Search tasks</label>
        <input id="engagement-query" className="field" value={search}
          onChange={(e) => setSearch(e.target.value)} placeholder="Search target URL or label…" />
        <button className="action">Search</button>
      </form>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        <label className="block text-xs text-muted">Sort
          <select className="field mt-1" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="priority">Priority (failed first)</option>
            <option value="due">Due soonest</option>
            <option value="newest">Newest first</option>
            <option value="oldest">Oldest first</option>
          </select>
        </label>
        <label className="block text-xs text-muted">Status
          <select className="field mt-1" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            {["proposed", "approved", "failed", "done", "skipped"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className="block text-xs text-muted">Priority
          <select className="field mt-1" value={priorityFilter} onChange={(e) => setPriorityFilter(e.target.value)}>
            <option value="">All priorities</option>
            {priorityLabels.map((label, i) => <option key={label} value={i}>{label}</option>)}
          </select>
        </label>
        <label className="block text-xs text-muted">Agent
          <select className="field mt-1" value={agentFilter} onChange={(e) => setAgentFilter(e.target.value)}>
            <option value="">All agents</option>
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
        </label>
      </div>

      {selectable.length ? (
        <div className="panel flex flex-wrap items-center gap-2" aria-label="Bulk actions">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allSelected} onChange={(e) =>
              setSelected(e.target.checked ? new Set(selectable.map((t) => t.id)) : new Set())} />
            Select all open ({selectable.length})
          </label>
          <span className="text-sm text-muted">{selected.size} selected</span>
          <button className="action" disabled={busy || !selected.size} onClick={() => void bulk("approve")}>Approve</button>
          <button className="action" disabled={busy || !selected.size} onClick={() => void bulk("retry")}>Retry failed</button>
          <button className="action" disabled={busy || !selected.size} onClick={() => void bulk("done")}>Mark done</button>
          <button className="action" disabled={busy || !selected.size} onClick={() => void bulk("skipped")}>Skip</button>
          <label className="flex items-center gap-2 text-xs text-muted">Set priority
            <select className="field w-auto" value={bulkPriority} onChange={(e) => setBulkPriority(Number(e.target.value))}>
              {priorityLabels.map((label, i) => <option key={label} value={i}>{label}</option>)}
            </select>
          </label>
          <button className="action" disabled={busy || !selected.size} onClick={() => void bulk("priority")}>Apply priority</button>
        </div>
      ) : null}

      {notice ? <p role="status" className="panel break-words text-sm">{notice}</p> : null}
      {error ? <p role="alert" className="panel break-words text-sm text-danger">{error}</p> : null}
      {loading ? <p role="status" className="panel text-sm">Loading queue…</p> : null}
      {!loading && !error && !tasks.length ? (
        <EmptyState compact icon="queue" title="Queue is empty"
          message="Engagement tasks are outreach actions an agent prepares for you. Add one from the Create tab, or clear the filters." />
      ) : null}
      <div className="space-y-3">{tasks.map((t) => taskCard(t))}</div>
    </div>
  );
}
