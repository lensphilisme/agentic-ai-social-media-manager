"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { ListSkeleton } from "@/components/Skeleton";
import { EmptyState } from "@/components/EmptyState";
import { SearchableSelect } from "@/components/FormKit";
import { REPLY_TEMPLATES } from "@/lib/reply-templates";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";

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

/** Wave 69: one task row, sanitised — null when it cannot be shown
 * honestly (no id / no target). Strings capped, priority clamped. */
function cleanTask(row: Record<string, unknown>): EngagementTask | null {
  const id = idNum(row.id);
  const targetUrl = str(row.target_url, "", 2000);
  if (id === null || !targetUrl) return null;
  const opt = (v: unknown, max = 2000) =>
    typeof v === "string" ? v.slice(0, max) : null;
  return {
    id, user_id: num(row.user_id), agent_id: num(row.agent_id),
    platform: str(row.platform, "facebook", 50),
    action_type: str(row.action_type, "comment", 50),
    target_url: targetUrl, target_label: opt(row.target_label, 300),
    status: str(row.status, "proposed", 50),
    priority: Math.min(3, Math.max(0, Math.floor(num(row.priority, 1)))),
    suggested_text: opt(row.suggested_text, 10000),
    approved_text: opt(row.approved_text, 10000),
    scheduled_at: opt(row.scheduled_at, 100),
    attempt_count: num(row.attempt_count),
    last_error: opt(row.last_error, 1000),
    last_attempt_at: opt(row.last_attempt_at, 100),
    next_retry_at: opt(row.next_retry_at, 100),
    created_at: str(row.created_at, "", 100),
  };
}

function cleanBulkResults(raw: unknown): {
  changed: number; failed: number;
  results: { task_id: number; ok: boolean; detail: string }[];
} {
  if (!isRec(raw) || !Array.isArray(raw.results)) {
    throw new Error("That bulk action could not be confirmed — check the queue, then try again.");
  }
  const { rows } = cleanRows(raw.results, (row) => {
    const taskId = idNum(row.task_id);
    return taskId === null ? null
      : { task_id: taskId, ok: bool(row.ok), detail: str(row.detail, "", 500) };
  }, (row) => row.task_id);
  return {
    changed: num(raw.changed, rows.filter((r) => r.ok).length),
    failed: num(raw.failed, rows.filter((r) => !r.ok).length),
    results: rows,
  };
}

function when(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function EngagementQueueClient({ agents }: { agents: { id: number; name: string }[] }) {
  const [tasks, setTasks] = useState<EngagementTask[]>([]);
  const [dropped, setDropped] = useState(0);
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
  const [summary, setSummary] = useState<{
    by_status: Record<string, number>; due_now: number;
    needs_draft: number; open: number;
  } | null>(null);
  const [draftEdits, setDraftEdits] = useState<Record<number, string>>({});

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ user_id: "1", sort, limit: "200" });
      if (status) params.set("status", status);
      if (priorityFilter) params.set("priority", priorityFilter);
      if (agentFilter) params.set("agent_id", agentFilter);
      if (query) params.set("q", query);
      const [rows, due, totals] = await Promise.all([
        apiGetJson<unknown>("/engagement/tasks?" + params, { signal }),
        apiGetJson<unknown>("/engagement/tasks/next-due?user_id=1", { signal }).catch(() => null),
        // True queue totals (the list caps at 200 filtered rows).
        apiGetJson<unknown>("/engagement/tasks/summary?user_id=1", { signal }).catch(() => null),
      ]);
      if (!signal?.aborted) {
        // Wave 69: whole queue payload wrong = honest error +
        // Refresh; bad tasks drop + count, good tasks render.
        if (!Array.isArray(rows)) {
          throw new Error("The engagement queue could not be loaded — try Refresh in a moment.");
        }
        const cleaned = cleanRows(rows, cleanTask, (row) => row.id);
        setTasks(cleaned.rows);
        setDropped(cleaned.dropped);
        setNextDue(isRec(due) ? cleanTask(due) : null);
        if (isRec(totals)) {
          const byStatus: Record<string, number> = {};
          if (isRec(totals.by_status)) {
            for (const [k, v] of Object.entries(totals.by_status)) byStatus[k] = num(v);
          }
          setSummary({
            by_status: byStatus, due_now: num(totals.due_now),
            needs_draft: num(totals.needs_draft), open: num(totals.open),
          });
        } else setSummary(null);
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

  // Wave 107: search as you type (300ms debounce, like Comments /
  // PostWorkspace) instead of type-then-click-Search; Enter/button
  // still apply immediately, Esc clears in one key.
  useEffect(() => {
    if (search === query) return;
    const timer = window.setTimeout(() => setQuery(search), 300);
    return () => window.clearTimeout(timer);
  }, [search, query]);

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
    } finally {
      setBusy(false);
      // Wave 79: same as comments bulk — clearing the selection
      // disables the focused button and drops focus to <body>.
      window.requestAnimationFrame(() => {
        if (document.activeElement === document.body) {
          document.getElementById("engagement-result")?.focus({ preventScroll: true });
        }
      });
    }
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
        const out = cleanBulkResults(await apiPostJson<unknown>(
          "/engagement/tasks/bulk",
          { task_ids: batch, action, priority: action === "priority" ? bulkPriority : null }));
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

  const bulkSuggest = () => run("Generate drafts", async () => {
    // Backend caps at 25 per request; existing drafts are kept.
    const ids = [...selected];
    let generated = 0;
    let kept = 0;
    const failures: string[] = [];
    for (let offset = 0; offset < ids.length; offset += 25) {
      const rawOut: unknown = await apiPostJson("/engagement/tasks/bulk-suggest",
        { task_ids: ids.slice(offset, offset + 25), regenerate: false });
      const out = cleanBulkResults(rawOut);
      generated += isRec(rawOut) ? num(rawOut.generated) : out.changed;
      kept += out.results.filter((r) => r.ok && r.detail === "draft already exists").length;
      failures.push(...out.results.filter((r) => !r.ok)
        .map((r) => "#" + r.task_id + ": " + r.detail));
    }
    return generated + " draft(s) generated" +
      (kept ? ", " + kept + " already had a draft (kept)" : "") +
      (failures.length ? ". Could not draft — " + failures.join(" · ") : "") + ".";
  });

  const selectable = tasks.filter((t) => openStatuses.has(t.status));
  const allSelected = selectable.length > 0 && selectable.every((t) => selected.has(t.id));
  const counts = tasks.reduce<Record<string, number>>((acc, t) => {
    acc[t.status] = (acc[t.status] || 0) + 1;
    return acc;
  }, {});

  const taskCard = (t: EngagementTask, highlight = false) => {
    // Wave 117: the next-due card duplicates the same task in the list,
    // so its field ids (and select name) need a suffix or label
    // associations point at the first copy.
    const idSuffix = highlight ? "-next" : "";
    return (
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
              <input type="checkbox" checked={selected.has(t.id)} aria-label={"Select task " + t.id + (highlight ? " (next due)" : "")}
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
      {openStatuses.has(t.status) ? (
        <div className="mt-3 space-y-2">
          <label className="sr-only" htmlFor={"draft-" + t.id + idSuffix}>
            Comment draft for task {t.id}
          </label>
          <textarea id={"draft-" + t.id + idSuffix} className="field w-full" rows={2}
            placeholder="No draft yet — generate one, pick a template, or type your own."
            value={draftEdits[t.id] ?? t.approved_text ?? t.suggested_text ?? ""}
            onChange={(e) => setDraftEdits({ ...draftEdits, [t.id]: e.target.value })} />
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2 text-xs text-muted">Template
              <select className="field w-auto" value="" aria-label={"Insert reply template into task " + t.id}
                onChange={(e) => {
                  const tpl = REPLY_TEMPLATES.find((r) => r.id === e.target.value);
                  if (tpl) setDraftEdits({ ...draftEdits, [t.id]: tpl.text });
                }}>
                <option value="">Insert template…</option>
                {REPLY_TEMPLATES.map((r) => (
                  <option key={r.id} value={r.id}>{r.label}</option>
                ))}
              </select>
            </label>
            <button className="action" disabled={busy ||
              (draftEdits[t.id] ?? t.approved_text ?? t.suggested_text ?? "") ===
              (t.approved_text ?? t.suggested_text ?? "")}
              onClick={() => void run("Save draft", async () => {
                await apiPatchJson("/engagement/tasks/" + t.id,
                  { approved_text: draftEdits[t.id] ?? "" });
                return "Draft saved for task #" + t.id + ".";
              })}>Save draft</button>
            <button className="action" disabled={
              !(draftEdits[t.id] ?? t.approved_text ?? t.suggested_text)}
              onClick={() => void run("Copy draft", async () => {
                await navigator.clipboard.writeText(
                  draftEdits[t.id] ?? t.approved_text ?? t.suggested_text ?? "");
                return "Draft for task #" + t.id + " copied — paste it in Facebook.";
              })}>Copy draft</button>
          </div>
        </div>
      ) : t.suggested_text || t.approved_text ? (
        <div className="mt-3 whitespace-pre-wrap break-words rounded-lg border border-stroke bg-inset-2 p-3 text-sm">
          {t.approved_text || t.suggested_text}
        </div>
      ) : null}
      {openStatuses.has(t.status) ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <a href={t.target_url} target="_blank" rel="noreferrer" className="action">Open target <span className="sr-only">(opens in a new tab)</span></a>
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
          <label className="sr-only" htmlFor={"fail-" + t.id + idSuffix}>Why did task {t.id} fail?</label>
          <input id={"fail-" + t.id + idSuffix} className="field min-w-0 flex-1" placeholder="It failed because… (e.g. rate limited)"
            value={failDrafts[t.id] || ""} onChange={(e) => setFailDrafts({ ...failDrafts, [t.id]: e.target.value })} />
          <button className="action" disabled={busy || !(failDrafts[t.id] || "").trim()}
            onClick={() => void run("Mark failed", async () => {
              const rawOut: unknown = await apiPostJson("/engagement/tasks/" + t.id + "/fail",
                { error: (failDrafts[t.id] || "").trim() });
              const out = isRec(rawOut) ? cleanTask(rawOut) : null;
              return "Task #" + t.id + " marked failed."
                + (out?.next_retry_at ? " Retry after " + when(out.next_retry_at) + " or use Retry now." : " Use Retry now when ready.");
            })}>Mark failed</button>
        </div>
      ) : null}
    </article>
    );
  };

  return (
    <div className="space-y-4">
      {nextDue ? (
        <section aria-label="Next due task" className="space-y-2">
          <h2 className="text-sm font-medium text-muted">Next due — do this one first</h2>
          {taskCard(nextDue, true)}
        </section>
      ) : null}

      <div className="flex flex-wrap items-center gap-2" aria-label="Queue summary">
        {["failed", "approved", "proposed", "done", "skipped"].map((s) => (
          <button key={s} type="button" aria-pressed={status === s}
            className="status-pill" title={"Show only " + s + " tasks"}
            onClick={() => setStatus(status === s ? "" : s)}>
            {s}: {(summary?.by_status[s] ?? counts[s]) || 0}
          </button>
        ))}
        {summary ? (
          <span className="text-xs text-muted">
            {summary.due_now} due now · {summary.needs_draft} open without a draft
          </span>
        ) : null}
        <button className="action" disabled={loading} onClick={() => void refresh()}>Refresh</button>
      </div>

      <form className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]" onSubmit={(e) => {
        e.preventDefault(); setQuery(search);
      }}>
        <label className="sr-only" htmlFor="engagement-query">Search tasks</label>
        <input id="engagement-query" type="search" className="field" value={search}
          onChange={(e) => setSearch(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") { setSearch(""); setQuery(""); } }}
          placeholder="Search target URL or label… (Esc clears)" />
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
        <SearchableSelect label="Agent" value={agentFilter} allowEmptyLabel="All agents"
          options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
          onChange={setAgentFilter} />
      </div>

      {selectable.length ? (
        <div className="panel flex flex-wrap items-center gap-2" aria-label="Bulk actions">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allSelected} onChange={(e) =>
              setSelected(e.target.checked ? new Set(selectable.map((t) => t.id)) : new Set())} />
            Select all open ({selectable.length})
          </label>
          <span className="text-sm text-muted">{selected.size} selected</span>
          <button className="action" disabled={busy}
            onClick={() => setSelected(new Set(
              selectable.filter((t) => t.status === "failed").map((t) => t.id)))}>
            Select failed</button>
          <button className="action" disabled={busy}
            onClick={() => setSelected(new Set(
              selectable.filter((t) => !t.suggested_text && !t.approved_text)
                .map((t) => t.id)))}>
            Select without draft</button>
          <button className="action" disabled={busy || !selected.size}
            onClick={() => void bulkSuggest()}>Generate drafts</button>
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

      {notice ? <p id="engagement-result" role="status" tabIndex={-1} className="panel break-words text-sm">{notice}</p> : null}
      {dropped > 0 ? <p role="alert" className="panel break-words text-sm text-warning">
        {droppedNote(dropped, "task")}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>Try again</button></p> : null}
      {error ? <p role="alert" className="panel break-words text-sm text-danger">{error}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>Try again</button></p> : null}
      {loading ? <ListSkeleton label="Loading queue…" /> : null}
      {!loading && !error && !tasks.length ? (
        <EmptyState compact icon="queue" title="Queue is empty"
          message="Engagement tasks are outreach actions an agent prepares for you. Add one from the Create tab, or clear the filters." />
      ) : null}
      <div className="cv-list space-y-3">{tasks.map((t) => taskCard(t))}</div>
    </div>
  );
}
