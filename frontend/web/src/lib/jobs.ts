import { apiGetJson, apiPostJson } from "./api";
import { isRec, numOrNull, str } from "./api-shape";
export type Job<T = unknown> = { id: string; status: string; progress?: number; result?: T; error?: string | null };

/** Wave 69: a generation job payload of the wrong shape used to
 * crash Studio (`job.status` on null) or spin forever on a status
 * that never arrives. Sanitise at the boundary: no id/status is an
 * honest error the caller shows with its retry. */
function cleanJob<T>(raw: unknown): Job<T> {
  if (!isRec(raw)) {
    throw new Error("Generation could not be checked — the server sent an incomplete answer. Try again in a moment.");
  }
  const id = typeof raw.id === "string" || typeof raw.id === "number" ? String(raw.id) : "";
  const status = str(raw.status, "", 50);
  if (!id || !status) {
    throw new Error("Generation could not be checked — the server sent an incomplete answer. Try again in a moment.");
  }
  const progress = numOrNull(raw.progress);
  return {
    id, status,
    ...(progress !== null ? { progress: Math.min(100, Math.max(0, progress)) } : {}),
    result: raw.result as T,
    error: typeof raw.error === "string" ? raw.error.slice(0, 1000) : null,
  };
}

export async function runJob<T>(kind: string, payload: unknown, onProgress?: (job: Job<T>) => void, signal?: AbortSignal): Promise<T> {
  let job = cleanJob<T>(await apiPostJson("/jobs", { kind, payload, idempotency_key: crypto.randomUUID() }, { signal }));
  const deadline = Date.now() + 15 * 60 * 1000;
  while (!["succeeded", "failed", "canceled", "cancelled"].includes(job.status)) {
    onProgress?.(job);
    if (signal?.aborted) throw new DOMException("Operation canceled", "AbortError");
    if (Date.now() > deadline) throw new Error("Still processing. Check Activity for the final result.");
    await new Promise((resolve) => setTimeout(resolve, document.visibilityState === "hidden" ? 5000 : 1500));
    job = cleanJob<T>(await apiGetJson(`/jobs/${encodeURIComponent(job.id)}`, { signal }));
  }
  onProgress?.(job);
  if (job.status !== "succeeded") throw new Error(job.error || "The operation did not complete.");
  if (job.result === undefined || job.result === null) {
    throw new Error("Generation finished without a result — nothing was posted. Try again in a moment.");
  }
  return job.result as T;
}
