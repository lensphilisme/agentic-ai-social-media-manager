"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { MediaPreview } from "@/components/MediaPreview";
import type { Job } from "@/lib/jobs";
import {
  canCancelJob, canRetryJob, durationLabel, jobKindLabel, jobStatusHint,
  jobStatusLabel,
} from "@/lib/ops-ux";
import { copyText } from "@/lib/account-ux";
import { isRec, numOrNull, str } from "@/lib/api-shape";

type Result = Record<string, unknown>;
type Detail = Job<Result> & {
  kind: string; created_at?: string | null; started_at?: string | null;
  finished_at?: string | null; retried_from?: string;
};
const done = new Set(["succeeded", "failed", "canceled"]);

function cleanDetail(raw: unknown, fallbackId: string): Detail {
  // Wave 69: wrong-shape job detail = honest error + Try again,
  // never detail.status on a string / result.items on a number.
  if (!isRec(raw)) {
    throw new Error("This job could not be loaded — the server sent an incomplete answer. Try again in a moment.");
  }
  const progress = numOrNull(raw.progress);
  const when = (v: unknown) => (typeof v === "string" ? v : null);
  return {
    id: typeof raw.id === "string" || typeof raw.id === "number"
      ? String(raw.id) : fallbackId,
    kind: str(raw.kind, "content", 100),
    status: str(raw.status, "unknown", 50),
    ...(progress !== null ? { progress: Math.min(100, Math.max(0, progress)) } : {}),
    result: isRec(raw.result) ? raw.result : undefined,
    error: typeof raw.error === "string" ? raw.error.slice(0, 1000) : null,
    created_at: when(raw.created_at), started_at: when(raw.started_at),
    finished_at: when(raw.finished_at),
    retried_from: typeof raw.retried_from === "string" ? raw.retried_from : undefined,
  };
}

function mediaUrls(result: Result) {
  const assets = Array.isArray(result.items) ? result.items : [result];
  return assets.flatMap((asset: unknown) => {
    if (!asset || typeof asset !== "object") return [];
    const { url, media_url } = asset as Result;
    const value = media_url || url;
    if (typeof value !== "string" || !/^(\/media-files\/|https:\/\/)/.test(value)) return [];
    return [value];
  });
}

function resultText(result: Result) {
  const safe = Object.fromEntries(
    Object.entries(result).filter(([key]) => !/base64|b64/i.test(key)),
  );
  const value = safe.output || safe.caption || safe.text || safe;
  return (typeof value === "string" ? value : JSON.stringify(value, (key, item: unknown) => /base64|b64/i.test(key) ? undefined : item, 2)).slice(0, 16000);
}

export function JobResult({ id }: { id: string }) {
  const [job, setJob] = useState<Detail | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmRetry, setConfirmRetry] = useState(false);
  const [retriedId, setRetriedId] = useState("");
  const [copied, setCopied] = useState(false);
  const timer = useRef<number>(undefined);
  const loadRef = useRef<((signal?: AbortSignal) => Promise<void>) | null>(null);

  const load = useCallback(async (signal?: AbortSignal) => {
    try {
      const detail = cleanDetail(await apiGetJson<unknown>("/jobs/" + id, { signal }), id);
      if (signal?.aborted) return;
      setJob(detail);
      setError("");
      if (!done.has(detail.status)) {
        // Slower while the tab is hidden; the status catches up on return.
        timer.current = window.setTimeout(
          () => void loadRef.current?.(signal),
          document.visibilityState === "hidden" ? 10000 : 2000);
      }
    } catch (cause) {
      if (!signal?.aborted) {
        setError(cause instanceof Error ? cause.message : "Could not load this job.");
      }
    }
  }, [id]);

  useEffect(() => { loadRef.current = load; }, [load]);

  useEffect(() => {
    const controller = new AbortController();
    const kickoff = window.setTimeout(() => void load(controller.signal), 0);
    return () => {
      controller.abort();
      window.clearTimeout(kickoff);
      window.clearTimeout(timer.current);
    };
  }, [load]);

  async function cancel() {
    setBusy(true);
    setError(""); setNotice("");
    try {
      setJob(cleanDetail(await apiPostJson<unknown>("/jobs/" + id + "/cancel", {}), id));
      setNotice("Job canceled before it started — no generation was used.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not cancel this job.");
      void load();
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    setBusy(true);
    setError(""); setNotice(""); setConfirmRetry(false);
    try {
      const created = cleanDetail(await apiPostJson<unknown>("/jobs/" + id + "/retry", {}), id);
      setRetriedId(created.id);
      setNotice("Retry started as a new job. This job stays as the record of the first attempt.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not retry this job.");
    } finally {
      setBusy(false);
    }
  }

  function download() {
    if (!job?.result) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(job.result, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "generation-result.json";
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <section className="panel space-y-4" aria-label="Job result">
      {error ? (
        <p role="alert" className="flex flex-wrap items-center justify-between gap-2 text-sm text-danger">
          {error}
          <button type="button" className="action min-h-11" onClick={() => void load()}>
            Try again
          </button>
        </p>
      ) : null}
      {job?.error ? <p role="alert" className="text-sm text-danger">{job.error}</p> : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {retriedId ? (
        <p className="text-sm">
          <Link className="action min-h-11" href={"/activity/jobs/" + encodeURIComponent(retriedId)}>
            Open the retry job
          </Link>
        </p>
      ) : null}
      {!job && !error ? <p role="status" className="text-sm">Loading job…</p> : null}
      {job ? (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-medium">{jobKindLabel(job.kind)}</h2>
          <span className="status-pill" role="status">
            {jobStatusLabel(job.status)}
            {typeof job.progress === "number" && job.status === "running" ? " · " + job.progress + "%" : ""}
          </span>
        </div>
      ) : null}
      {job ? (
        <div className="space-y-1 text-sm text-muted">
          <p>{jobStatusHint(job.status)}</p>
          <p className="text-xs">
            {job.created_at ? `Requested ${new Date(job.created_at).toLocaleString()}` : ""}
            {job.started_at ? ` · started ${new Date(job.started_at).toLocaleString()}` : ""}
            {job.finished_at ? ` · finished ${new Date(job.finished_at).toLocaleString()}` : ""}
            {durationLabel(job.started_at || job.created_at, job.finished_at)
              ? ` · took ${durationLabel(job.started_at || job.created_at, job.finished_at)}` : ""}
          </p>
          <p className="flex flex-wrap items-center gap-2 text-xs">
            <span className="break-all">Job {job.id}</span>
            <button type="button" className="action min-h-11 !px-2 text-xs"
              onClick={() => void copyText(job.id).then((ok) => setCopied(ok))}>
              {copied ? "Copied" : "Copy job id"}
            </button>
          </p>
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {job && canCancelJob(job.status) ? (
          <button type="button" className="action min-h-11" onClick={() => void cancel()} disabled={busy}>
            {busy ? "Canceling…" : "Cancel queued job"}
          </button>
        ) : null}
        {job && canRetryJob(job.status) && !retriedId ? (
          confirmRetry ? (
            <>
              <button type="button" className="action action-primary min-h-11"
                onClick={() => void retry()} disabled={busy}>
                {job.status === "failed"
                  ? "Yes, run it again (may use generation allowance)"
                  : "Yes, run it again"}
              </button>
              <button type="button" className="action min-h-11"
                onClick={() => setConfirmRetry(false)}>
                Keep as is
              </button>
            </>
          ) : (
            <button type="button" className="action min-h-11"
              onClick={() => setConfirmRetry(true)} disabled={busy}>
              Retry job
            </button>
          )
        ) : null}
        {job && !done.has(job.status) ? (
          <button type="button" className="action min-h-11" onClick={() => void load()}>
            Refresh status
          </button>
        ) : null}
      </div>
      {job?.result ? (
        <>
          <MediaPreview urls={mediaUrls(job.result)} caption="Generation result" />
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-all rounded-xl bg-inset-2 p-3 text-sm">{resultText(job.result)}</pre>
          <button type="button" className="action min-h-11" onClick={download}>Download result</button>
        </>
      ) : null}
    </section>
  );
}
