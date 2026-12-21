"use client";

import { useState } from "react";
import Link from "next/link";
import { apiPostJson } from "@/lib/api";
import type { Job } from "@/lib/jobs";

/**
 * Wave 42: was a minified one-liner rendering raw status text. Now a
 * status pill with a state dot, a real progress bar when the job
 * reports a percentage, and the id in mono meta type. Behaviour
 * (cancel queued/pending, link to Activity) is unchanged.
 */
const DOT: Record<string, string> = {
  queued: "bg-[var(--warning)]",
  pending: "bg-[var(--warning)]",
  running: "bg-[var(--accent-2)]",
  succeeded: "bg-[var(--success)]",
  failed: "bg-[var(--danger)]",
  canceled: "bg-[var(--muted-2)]",
  cancelled: "bg-[var(--muted-2)]",
};

export function JobNotice({ job }: { job: Job | null }) {
  const [error, setError] = useState("");
  const [canceling, setCanceling] = useState(false);
  if (!job) return null;
  const active = ["queued", "running", "pending"].includes(job.status);
  const pct = typeof job.progress === "number" ? Math.min(100, Math.max(0, Math.round(job.progress))) : null;

  async function cancel() {
    if (!job) return;
    setCanceling(true);
    setError("");
    try {
      await apiPostJson(`/jobs/${job.id}/cancel`, {});
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not cancel");
    } finally {
      setCanceling(false);
    }
  }

  return (
    <div className="panel space-y-3 text-sm" role="status">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">Generation</span>
        <span className="status-pill items-center gap-1.5">
          <span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full ${DOT[job.status] ?? "bg-[var(--muted-2)]"}`} />
          {job.status}
          {pct !== null ? <span className="ds-nums text-muted">· {pct}%</span> : null}
        </span>
      </div>
      {pct !== null && active ? (
        <div
          role="progressbar"
          aria-label="Generation progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={pct}
          className="h-1.5 overflow-hidden rounded-full bg-surface-3"
        >
          <div
            className="h-full rounded-full bg-[var(--accent-2)] transition-[width] duration-300 ease-out motion-reduce:transition-none"
            style={{ width: `${pct}%` }}
          />
        </div>
      ) : null}
      <p className="break-all font-mono text-xs text-muted-2">Job {job.id}</p>
      {active ? (
        <p className="text-xs leading-relaxed text-muted">
          You can leave this page and check Activity. Canceling is available before processing starts.
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {["queued", "pending"].includes(job.status) ? (
          <button type="button" className="action" disabled={canceling} aria-busy={canceling || undefined} onClick={() => void cancel()}>
            {canceling ? <span aria-hidden="true" className="ds-spinner" /> : null}
            {canceling ? "Canceling…" : "Cancel queued job"}
          </button>
        ) : null}
        <Link className="action" href="/activity">Open Activity</Link>
      </div>
      {error ? <p role="alert" className="leading-relaxed text-danger">{error}</p> : null}
    </div>
  );
}
