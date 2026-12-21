"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import {
  canCancelJob, canRetryJob, durationLabel, jobKindLabel, jobStatusHint,
  jobStatusLabel, showingLabel, toggleSelected,
} from "@/lib/ops-ux";
import { ListSkeleton } from "@/components/Skeleton";
import { cleanRows, droppedNote, isRec, num, numOrNull, str } from "@/lib/api-shape";

export type JobRow = {
  id: string; kind: string; status: string; progress?: number;
  error?: string | null; created_at?: string | null;
  started_at?: string | null; finished_at?: string | null;
};

const PAGE_SIZE = 25;
const STATUS_FILTERS: [string, string][] = [
  ["", "All"], ["queued", "Waiting"], ["running", "Working"],
  ["failed", "Failed"], ["succeeded", "Done"], ["canceled", "Canceled"],
];

/** Wave 37 generation-job management: search/filter the job log,
 * cancel queued jobs (one or selected), retry failed/canceled ones
 * as new jobs. Polls only while something is actually in flight. */
function cleanJobRow(row: Record<string, unknown>): JobRow | null {
  const id = typeof row.id === "string" || typeof row.id === "number"
    ? String(row.id) : "";
  if (!id) return null;
  const progress = numOrNull(row.progress);
  const when = (v: unknown) => (typeof v === "string" ? v : null);
  return {
    id, kind: str(row.kind, "content", 100), status: str(row.status, "unknown", 50),
    ...(progress !== null ? { progress: Math.min(100, Math.max(0, progress)) } : {}),
    error: typeof row.error === "string" ? row.error.slice(0, 1000) : null,
    created_at: when(row.created_at), started_at: when(row.started_at),
    finished_at: when(row.finished_at),
  };
}

export function JobsPanel({ zone }: { zone: string }) {
  const [items, setItems] = useState<JobRow[]>([]);
  const [dropped, setDropped] = useState(0);
  const [total, setTotal] = useState<number | null>(null);
  const [statusCounts, setStatusCounts] = useState<Record<string, number>>({});
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyIds, setBusyIds] = useState<Set<string>>(new Set());
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [confirmRetry, setConfirmRetry] = useState<string | null>(null);
  const seq = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  const load = useCallback(async (nextOffset: number, append: boolean,
                                  preserve = false) => {
    const mine = ++seq.current;
    // Poll refreshes (preserve) merge the first page into what is
    // shown: no loading flicker, loaded pages and the cancel
    // selection survive a status update.
    if (!preserve) setLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(PAGE_SIZE), offset: String(nextOffset),
      });
      if (status) params.set("status", status);
      if (debouncedQuery) params.set("q", debouncedQuery);
      const raw: unknown = await apiGetJson("/jobs?" + params);
      if (mine !== seq.current) return;
      // Wave 69: whole payload wrong = honest error + Try again;
      // bad job rows drop + count.
      if (!isRec(raw) || !Array.isArray(raw.items)) {
        throw new Error("Generation jobs could not be loaded — try again in a moment.");
      }
      const cleaned = cleanRows(raw.items, cleanJobRow, (row) => row.id);
      const counts: Record<string, number> = {};
      if (isRec(raw.status_counts)) {
        for (const [k, v] of Object.entries(raw.status_counts)) counts[k] = num(v);
      }
      const data = {
        items: cleaned.rows,
        total: numOrNull(raw.total) ?? undefined,
        status_counts: counts,
      };
      setDropped(cleaned.dropped);
      setItems((current) => {
        if (preserve) {
          const fresh = new Map(data.items.map((job) => [job.id, job]));
          const merged = current.map((job) => fresh.get(job.id) ?? job);
          const known = new Set(current.map((job) => job.id));
          return [...data.items.filter((job) => !known.has(job.id)), ...merged];
        }
        if (!append) return data.items;
        const seen = new Set(current.map((job) => job.id));
        return [...current, ...data.items.filter((job) => !seen.has(job.id))];
      });
      setTotal(data.total ?? null);
      setStatusCounts(data.status_counts ?? {});
      if (!preserve) setOffset(nextOffset);
      setError("");
      if (!append && !preserve) setSelected(new Set());
    } catch (cause) {
      if (mine === seq.current) {
        setError(cause instanceof Error ? cause.message : "Could not load generation jobs.");
      }
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }, [status, debouncedQuery]);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(0, false), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  const inFlight = items.some((job) => job.status === "queued" || job.status === "running");
  useEffect(() => {
    if (!inFlight) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load(0, false, true);
    }, 10000);
    return () => window.clearInterval(timer);
  }, [inFlight, load]);

  function setBusy(id: string, on: boolean) {
    setBusyIds((cur) => {
      const next = new Set(cur);
      if (on) next.add(id); else next.delete(id);
      return next;
    });
  }

  async function cancel(job: JobRow) {
    setBusy(job.id, true); setError(""); setNotice("");
    try {
      const raw: unknown = await apiPostJson(`/jobs/${job.id}/cancel`, {});
      const updated = isRec(raw) ? cleanJobRow(raw) : null;
      setItems((cur) => cur.map((row) => (row.id === job.id
        ? { ...row, ...(updated ?? {}), status: updated?.status ?? "canceled" } : row)));
      setNotice("Job canceled before it started — no generation was used.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not cancel that job.");
      void load(0, false);
    } finally { setBusy(job.id, false); }
  }

  async function retry(job: JobRow) {
    setBusy(job.id, true); setError(""); setNotice(""); setConfirmRetry(null);
    try {
      const raw: unknown = await apiPostJson(`/jobs/${job.id}/retry`, {});
      const created = isRec(raw) ? cleanJobRow(raw) : null;
      setNotice(`Retry started as a new ${jobKindLabel(created?.kind ?? job.kind).toLowerCase()} job.`);
      await load(0, false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not retry that job.");
    } finally { setBusy(job.id, false); }
  }

  async function bulkCancel() {
    const ids = [...selected].filter((id) =>
      items.some((job) => job.id === id && canCancelJob(job.status)));
    if (!ids.length) return;
    setError(""); setNotice("");
    ids.forEach((id) => setBusy(id, true));
    try {
      const raw: unknown = await apiPostJson("/jobs/bulk-cancel", { ids });
      const result = isRec(raw)
        ? { canceled: num(raw.canceled), failed: num(raw.failed) }
        : { canceled: 0, failed: ids.length };
      setNotice(`${result.canceled} job${result.canceled === 1 ? "" : "s"} canceled.`
        + (result.failed ? ` ${result.failed} had already started or finished.` : ""));
      setSelected(new Set());
      await load(0, false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not cancel those jobs.");
    } finally { ids.forEach((id) => setBusy(id, false)); }
  }

  const queuedShown = items.filter((job) => canCancelJob(job.status));
  const selectedQueued = [...selected].filter((id) =>
    queuedShown.some((job) => job.id === id)).length;

  return (
    <section className="space-y-3" aria-labelledby="jobs-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="jobs-heading" className="text-lg font-semibold">Generation jobs</h2>
        <button type="button" className="action min-h-11" disabled={loading}
          onClick={() => void load(0, false)}>
          {loading ? "Refreshing…" : "Refresh jobs"}
        </button>
      </div>
      <label className="block text-sm">Search jobs
        <input type="search" className="field mt-1 min-h-11 w-full" value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") setQuery(""); }}
          placeholder="Kind, job id, or error… (Esc clears)" />
      </label>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Job status filter">
        {STATUS_FILTERS.map(([value, label]) => (
          <button key={value || "all"} type="button" aria-pressed={status === value}
            className={"action min-h-11 " + (status === value ? "action-primary" : "")}
            onClick={() => setStatus(value)}>
            {label}{value && statusCounts[value] ? ` (${statusCounts[value]})` : ""}
          </button>
        ))}
      </div>
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="alert" className="panel text-sm text-warning">
        {droppedNote(dropped, "job")}{" "}
        <button type="button" className="underline" onClick={() => void load(0, false)}>Try again</button></p> : null}
      {error ? (
        <p role="alert" className="panel flex flex-wrap items-center justify-between gap-2 text-sm text-danger">
          {error}
          <button type="button" className="action min-h-11" onClick={() => void load(0, false)}>
            Try again
          </button>
        </p>
      ) : null}
      {items.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted" role="status">
            {showingLabel(items.length, total, "job")}
            {inFlight ? " · updates automatically while jobs run" : ""}
          </span>
          {queuedShown.length > 1 ? (
            <label className="flex min-h-11 items-center gap-2 text-sm">
              <input type="checkbox"
                checked={queuedShown.every((job) => selected.has(job.id))}
                onChange={(event) => setSelected(event.target.checked
                  ? new Set(queuedShown.map((job) => job.id)) : new Set())} />
              Select waiting
            </label>
          ) : null}
          {selectedQueued ? (
            <button type="button" className="action min-h-11"
              onClick={() => void bulkCancel()}>
              Cancel {selectedQueued} selected
            </button>
          ) : null}
        </div>
      ) : null}
      {loading && !items.length ? <ListSkeleton label="Loading generation jobs…" rows={2} /> : null}
      {!loading && !items.length && !error ? (
        <div className="panel space-y-3 text-sm text-muted">
          <p>{status || debouncedQuery
            ? "No generation jobs match that search and filter."
            : "No generation jobs yet. Image, media and text generation requests will appear here with their status."}</p>
          {status || debouncedQuery ? (
            <button type="button" className="action min-h-11"
              onClick={() => { setStatus(""); setQuery(""); setDebouncedQuery(""); }}>
              Clear search and filters
            </button>
          ) : null}
        </div>
      ) : null}
      <ol className="cv-list space-y-3">
        {items.map((job) => {
          const waited = job.status === "queued"
            ? durationLabel(job.created_at, null)
            : durationLabel(job.started_at || job.created_at, job.finished_at);
          return (
            <li key={job.id} className="panel space-y-2">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="flex min-w-0 items-start gap-2">
                  {canCancelJob(job.status) ? (
                    <label className="flex min-h-11 items-center"
                      aria-label={`Select waiting job: ${jobKindLabel(job.kind)}`}>
                      <input type="checkbox" checked={selected.has(job.id)}
                        onChange={() => setSelected((cur) => toggleSelected(cur, job.id))} />
                    </label>
                  ) : null}
                  <div className="min-w-0">
                    <h3 className="break-words font-medium">{jobKindLabel(job.kind)}</h3>
                    <p className="text-xs text-muted">
                      {job.created_at ? formatWhen(job.created_at, zone) : ""}
                      {waited ? ` · ${job.status === "queued" ? "waiting" : "took"} ${waited}` : ""}
                      {typeof job.progress === "number" && job.status === "running"
                        ? ` · ${job.progress}%` : ""}
                    </p>
                  </div>
                </div>
                <span className="status-pill">{jobStatusLabel(job.status)}</span>
              </div>
              {job.error ? <p className="break-words text-sm text-danger">{job.error}</p> : null}
              <p className="text-xs text-muted">{jobStatusHint(job.status)}</p>
              <div className="flex flex-wrap gap-2">
                <Link className="action min-h-11" href={"/activity/jobs/" + encodeURIComponent(job.id)}>
                  View job
                </Link>
                {canCancelJob(job.status) ? (
                  <button type="button" className="action min-h-11"
                    disabled={busyIds.has(job.id)} onClick={() => void cancel(job)}>
                    {busyIds.has(job.id) ? "Canceling…" : "Cancel job"}
                  </button>
                ) : null}
                {canRetryJob(job.status) ? (
                  confirmRetry === job.id ? (
                    <>
                      <button type="button" className="action action-primary min-h-11"
                        disabled={busyIds.has(job.id)} onClick={() => void retry(job)}>
                        {job.status === "failed"
                          ? "Yes, run it again (may use generation allowance)"
                          : "Yes, run it again"}
                      </button>
                      <button type="button" className="action min-h-11"
                        onClick={() => setConfirmRetry(null)}>
                        Keep as is
                      </button>
                    </>
                  ) : (
                    <button type="button" className="action min-h-11"
                      disabled={busyIds.has(job.id)}
                      onClick={() => setConfirmRetry(job.id)}>
                      Retry job
                    </button>
                  )
                ) : null}
              </div>
            </li>
          );
        })}
      </ol>
      {total !== null && items.length < total ? (
        <button type="button" className="action min-h-11" disabled={loading}
          onClick={() => void load(offset + PAGE_SIZE, true)}>
          {loading ? "Loading…" : `Load more jobs (${items.length} of ${total})`}
        </button>
      ) : null}
    </section>
  );
}
