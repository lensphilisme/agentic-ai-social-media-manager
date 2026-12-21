/** Wave 37 pure helpers for notifications / activity / jobs / delivery
 * log UX. Kept side-effect free so they can be asserted in node. */

export type Severity = "info" | "warning" | "error";

export const SEVERITY_LABELS: Record<Severity, string> = {
  error: "Problems",
  warning: "Warnings",
  info: "Updates",
};

// Wave 90: severityLabel removed — no callers; module ships in shell JS.

/** Specific destination wording instead of a generic "Open" on every
 * notification/alert row — the label says where the tap lands. */
export function notificationActionLabel(kind: string, href: string): string {
  if (typeof kind !== "string") kind = "";
  if (typeof href !== "string") href = "";
  if (kind === "comment_needs_reply" || href.startsWith("/comments")) return "Open comments";
  if (kind === "token_issue" || href.startsWith("/pages")) return "Reconnect Page";
  if (kind === "quota" || href.startsWith("/account")) return "See limits";
  if (href.startsWith("/scheduler")) return "Open calendar";
  if (href.startsWith("/activity")) return "Open activity";
  if (href.startsWith("/studio")) return "Open post";
  if (href.startsWith("/agents")) return "Open agents";
  return "Open";
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "canceled" | string;

export function jobStatusLabel(status: JobStatus): string {
  if (typeof status !== "string" || !status) return "Unknown";
  switch (status) {
    case "queued": return "Waiting";
    case "running": return "Working";
    case "succeeded": return "Done";
    case "failed": return "Failed";
    case "canceled":
    case "cancelled": return "Canceled";
    default: return status.replaceAll("_", " ");
  }
}

/** Plain-language next step per job status (never promises a cancel
 * or retry the backend would refuse). */
export function jobStatusHint(status: JobStatus): string {
  switch (status) {
    case "queued": return "Not started yet — you can cancel it before the provider request begins.";
    case "running": return "The provider has started; it cannot be canceled now.";
    case "succeeded": return "Finished. The result is saved on this job.";
    case "failed": return "It did not finish. Retrying starts a new job with the same inputs.";
    case "canceled":
    case "cancelled": return "Stopped before it ran. Retrying starts a new job with the same inputs.";
    default: return "";
  }
}

export function canCancelJob(status: JobStatus): boolean {
  return status === "queued";
}

export function canRetryJob(status: JobStatus): boolean {
  return status === "failed" || status === "canceled" || status === "cancelled";
}

export function jobKindLabel(kind: string): string {
  if (typeof kind !== "string" || !kind) return "Generation job";
  const known: Record<string, string> = {
    content: "Text generation",
    image: "Image generation",
    media: "Media generation",
    media_many: "Media generation (batch)",
    reply_suggestion: "Reply suggestion",
    browser: "Browser capture",
    vision: "Image description",
    video_understand: "Video understanding",
    veo_generate: "Video generation",
    stability_remove_background: "Remove background",
    stability_relight: "Relight image",
  };
  return known[kind] ?? kind.replaceAll("_", " ");
}

/** Elapsed/queue duration in compact human form; "" when unknown. */
export function durationLabel(fromIso: string | null | undefined,
                              toIso: string | null | undefined): string {
  if (!fromIso) return "";
  const from = Date.parse(fromIso);
  const to = toIso ? Date.parse(toIso) : Date.now();
  if (Number.isNaN(from) || Number.isNaN(to) || to < from) return "";
  const seconds = Math.round((to - from) / 1000);
  if (seconds < 5) return "a few seconds";
  if (seconds < 90) return `${seconds} seconds`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 90) return `${minutes} minute${minutes === 1 ? "" : "s"}`;
  const hours = Math.round(minutes / 60);
  if (hours < 48) return `${hours} hour${hours === 1 ? "" : "s"}`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"}`;
}

export type DeliveryStatus = "pending" | "delivered" | "failed" | string;

export function deliveryStatusLabel(status: DeliveryStatus): string {
  if (typeof status !== "string" || !status) return "Unknown";
  switch (status) {
    case "pending": return "Waiting to retry";
    case "delivered": return "Delivered";
    case "failed": return "Failed";
    default: return status;
  }
}

/** What happens next for a delivery row, incl. its automatic retry. */
export function deliveryNextStep(delivery: {
  status: string; attempts: number; next_attempt_at?: string | null;
}): string {
  if (delivery.status === "delivered") return "The receiver accepted it.";
  if (delivery.status === "failed") {
    return "Automatic retries are used up. Retry now sends it again with a fresh set of attempts.";
  }
  if (delivery.status === "pending") {
    return delivery.attempts > 0
      ? "It retries automatically with backoff — or retry now to send immediately."
      : "Queued for its first attempt — or retry now to send immediately.";
  }
  return "";
}

export function canRetryDelivery(status: DeliveryStatus): boolean {
  return status === "failed" || status === "pending";
}

/** "3 of 42" style summary; honest when the total is unknown. */
export function showingLabel(shown: number, total: number | null | undefined,
                             noun = "item"): string {
  const plural = total === 1 || (total == null && shown === 1) ? noun
    : noun.endsWith("y") ? `${noun.slice(0, -1)}ies` : `${noun}s`;
  if (total == null) return `Showing ${shown} ${plural}`;
  if (shown >= total) return `Showing all ${total} ${plural}`;
  return `Showing ${shown} of ${total} ${plural}`;
}

/** Toggle an id in a selection set without mutating the original. */
export function toggleSelected<T>(selected: ReadonlySet<T>, id: T): Set<T> {
  const next = new Set(selected);
  if (next.has(id)) next.delete(id); else next.add(id);
  return next;
}

/** Wave 50 summary feed shape (operations activity/alerts
 * ``summary=true``): names in id->name maps, repeated details
 * interned in ``details`` behind ``detail_ref``, nulls omitted.
 * Normalizes back to the full row shape every card already renders,
 * so the trim is invisible above this line. Full-shape payloads
 * (no maps) pass through with names/details already inline. */
export type OpsFeedRow = {
  id: string;
  kind: string;
  status: string;
  label: string;
  detail?: string | null;
  detail_ref?: number;
  created_at?: string | null;
  target_id?: string | null;
  agent_id?: number | null;
  page_id?: number | null;
  agent_name?: string | null;
  page_name?: string | null;
  acknowledged?: boolean;
};

export type OpsFeedPayload = {
  items: OpsFeedRow[];
  total?: number | null;
  agents?: Record<string, string>;
  pages?: Record<string, string>;
  details?: string[];
};

export function normalizeOpsFeed(payload: unknown): {
  items: (OpsFeedRow & { detail: string; created_at: string | null; agent_name: string | null; page_name: string | null })[];
  total: number | null;
  dropped: number;
  malformed: boolean;
} {
  // Wave 69: this feed backs Activity + the dashboard attention
  // strip. A whole payload of the wrong shape is `malformed` (the
  // caller shows its error + retry); bad rows inside a good payload
  // are dropped and counted, never a white screen.
  const rec = (v: unknown): Record<string, unknown> | null =>
    typeof v === "object" && v !== null && !Array.isArray(v)
      ? (v as Record<string, unknown>) : null;
  const body = rec(payload);
  if (!body || !Array.isArray(body.items)) {
    return { items: [], total: null, dropped: 0, malformed: true };
  }
  const nameMap = (v: unknown): Record<string, string> => {
    const out: Record<string, string> = {};
    const map = rec(v);
    if (map) for (const [k, val] of Object.entries(map)) {
      if (typeof val === "string") out[k] = val.slice(0, 200);
    }
    return out;
  };
  const agents = nameMap(body.agents);
  const pages = nameMap(body.pages);
  const details = Array.isArray(body.details)
    ? body.details.map((d) => (typeof d === "string" ? d.slice(0, 2000) : ""))
    : [];
  const text = (v: unknown, max: number) =>
    typeof v === "string" ? v.slice(0, max) : null;
  const items: (OpsFeedRow & { detail: string; created_at: string | null; agent_name: string | null; page_name: string | null })[] = [];
  const seen = new Set<string>();
  let dropped = 0;
  for (const raw of body.items) {
    const row = rec(raw);
    const id = row && (typeof row.id === "string" || typeof row.id === "number")
      ? String(row.id) : "";
    const label = row ? text(row.label, 500) : null;
    if (!row || !id || label === null || seen.has(id)) { dropped += 1; continue; }
    seen.add(id);
    const detailRef = typeof row.detail_ref === "number" && Number.isInteger(row.detail_ref)
      ? row.detail_ref : null;
    const agentId = typeof row.agent_id === "number" ? row.agent_id : null;
    const pageId = typeof row.page_id === "number" ? row.page_id : null;
    items.push({
      id,
      kind: text(row.kind, 100) ?? "event",
      status: text(row.status, 100) ?? "unknown",
      label,
      detail: text(row.detail, 2000)
        ?? (detailRef !== null ? details[detailRef] ?? "" : ""),
      created_at: text(row.created_at, 100),
      target_id: typeof row.target_id === "string" || typeof row.target_id === "number"
        ? String(row.target_id) : null,
      agent_id: agentId,
      page_id: pageId,
      agent_name: text(row.agent_name, 200)
        ?? (agentId !== null ? agents[String(agentId)] ?? null : null),
      page_name: text(row.page_name, 200)
        ?? (pageId !== null ? pages[String(pageId)] ?? null : null),
      acknowledged: row.acknowledged === true,
    });
  }
  const totalRaw = typeof body.total === "number" ? body.total
    : typeof body.total === "string" && body.total.trim() ? Number(body.total) : NaN;
  return {
    items,
    total: Number.isFinite(totalRaw) && totalRaw >= 0 ? Math.floor(totalRaw) : null,
    dropped,
    malformed: false,
  };
}
