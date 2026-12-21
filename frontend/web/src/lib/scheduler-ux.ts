/**
 * Wave 32 scheduler/calendar/evergreen/series workflow helpers.
 * Pure functions only (node-assertable): bulk-preview shaping,
 * calendar quick-select sets, evergreen search/filter/sort, and
 * series planned-date math. Server stays the source of truth for
 * conflicts — these only shape what it returns / what is on screen.
 */

import { bool, cleanRows, idNum, isRec, num, str } from "./api-shape";

export type BulkResult = {
  id: number;
  ok: boolean;
  error?: string;
  post_status?: string;
  approved?: boolean;
  scheduled_time?: string | null;
  conflicts_with?: number[];
};

export type BulkResponse = {
  action: string;
  dry_run?: boolean;
  results: BulkResult[];
  succeeded: number;
  failed: number;
  conflict_count?: number;
};

/** One-line summary of a bulk preview: what would happen, honestly. */
export function bulkPreviewSummary(preview: BulkResponse): string {
  const parts = [
    `${preview.succeeded} of ${preview.results.length} can move`,
  ];
  if (preview.failed) parts.push(`${preview.failed} cannot (listed below)`);
  const conflicts = preview.results.filter((r) => r.conflicts_with?.length);
  if (conflicts.length) {
    parts.push(
      `${conflicts.length} would land within 30 minutes of another post ` +
        `for the same Page (${conflicts
          .map((r) => `#${r.id} ↔ ${r.conflicts_with!.map((c) => `#${c}`).join(", ")}`)
          .join(" · ")})`,
    );
  }
  return parts.join(" · ") + ".";
}

/** Wave 69: sanitise a bulk-action response (calendar/evergreen).
 * Whole payload wrong = throw for the caller's error + retry; bad
 * result rows drop, counts fall back to the rows actually shown. */
export function cleanBulkResponse(raw: unknown): BulkResponse {
  if (!isRec(raw) || !Array.isArray(raw.results)) {
    throw new Error("That bulk action could not be confirmed — check the list, then try again.");
  }
  const { rows } = cleanRows(raw.results, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    return {
      id, ok: bool(row.ok),
      error: typeof row.error === "string" ? row.error.slice(0, 500) : undefined,
      post_status: typeof row.post_status === "string" ? row.post_status : undefined,
      approved: typeof row.approved === "boolean" ? row.approved : undefined,
      scheduled_time: typeof row.scheduled_time === "string" ? row.scheduled_time : null,
      conflicts_with: Array.isArray(row.conflicts_with)
        ? row.conflicts_with.map((c) => idNum(c)).filter((c): c is number => c !== null)
        : undefined,
    } satisfies BulkResult;
  }, (row) => row.id);
  return {
    action: str(raw.action, "", 100),
    dry_run: bool(raw.dry_run),
    results: rows,
    succeeded: typeof raw.succeeded === "number" || typeof raw.succeeded === "string"
      ? num(raw.succeeded) : rows.filter((r) => r.ok).length,
    failed: typeof raw.failed === "number" || typeof raw.failed === "string"
      ? num(raw.failed) : rows.filter((r) => !r.ok).length,
    conflict_count: num(raw.conflict_count),
  };
}

export function bulkNeedsConfirm(preview: BulkResponse): boolean {
  return preview.failed > 0 || (preview.conflict_count ?? 0) > 0;
}

export type CalendarLike = {
  id: number;
  content: string;
  content_type: string;
  agent_name: string;
  page_name: string;
  post_status: string;
  approved: boolean;
  movable: boolean;
  scheduled_time: string | null;
  conflicts_with: number[];
};

/** Accent-insensitive multi-term AND search over calendar items. */
export function filterCalendarItems<T extends CalendarLike>(
  items: T[],
  query: string,
): T[] {
  const terms = query
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  if (!terms.length) return items;
  return items.filter((item) => {
    const haystack = (`${item.content} ${item.content_type} ${item.agent_name} ` +
      `${item.page_name} ${item.post_status} #${item.id}`)
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase();
    return terms.every((term) => haystack.includes(term));
  });
}

export type QuickSelectKind = "conflicts" | "approval" | "overdue";

/** Movable ids for the calendar quick-select chips. */
export function quickSelectIds(
  items: CalendarLike[],
  kind: QuickSelectKind,
  nowMs: number,
): number[] {
  return items
    .filter((item) => {
      if (!item.movable) return false;
      if (kind === "conflicts") return item.conflicts_with.length > 0;
      if (kind === "approval") return !item.approved;
      return (
        item.post_status === "scheduled" &&
        item.scheduled_time !== null &&
        Date.parse(item.scheduled_time) < nowMs
      );
    })
    .map((item) => item.id);
}

/**
 * Client-side conflict check for one exact-time move, against the
 * items in the current calendar view (same Page, ±30 minutes).
 * Labelled as view-scoped in the UI; bulk moves use the server
 * dry-run which sees the whole queue.
 */
export function viewConflicts(
  items: (CalendarLike & { page_id?: number })[],
  selfId: number,
  pageId: number | undefined,
  iso: string,
): number[] {
  if (pageId === undefined) return [];
  const when = Date.parse(iso);
  if (Number.isNaN(when)) return [];
  return items
    .filter(
      (item) =>
        item.id !== selfId &&
        item.page_id === pageId &&
        ["scheduled", "queued", "publishing", "draft"].includes(item.post_status) &&
        item.scheduled_time !== null &&
        Math.abs(Date.parse(item.scheduled_time) - when) <= 30 * 60_000,
    )
    .map((item) => item.id)
    .sort((a, b) => a - b);
}

export type EvergreenLike = {
  post_id: number;
  content: string;
  agent_name: string;
  status: string;
  evergreen: boolean;
  recycle_count: number;
  next_eligible_at: string | null;
  published_time: string | null;
};

export type EvergreenSort = "due" | "next" | "recycles" | "newest";

export function filterEvergreen<T extends EvergreenLike>(
  items: T[],
  query: string,
  status: string,
): T[] {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  return items.filter((item) => {
    if (status !== "all" && item.status !== status) return false;
    const haystack = `${item.content} ${item.agent_name} #${item.post_id}`.toLowerCase();
    return terms.every((term) => haystack.includes(term));
  });
}

const STATUS_RANK: Record<string, number> = {
  due: 0,
  cooling_down: 1,
  exhausted: 2,
  not_published: 3,
  off: 4,
};

export function sortEvergreen<T extends EvergreenLike>(
  items: T[],
  sort: EvergreenSort,
): T[] {
  const by = [...items];
  const time = (iso: string | null) =>
    iso ? Date.parse(iso) : Number.POSITIVE_INFINITY;
  if (sort === "due") {
    by.sort(
      (a, b) =>
        (STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9) ||
        time(a.next_eligible_at) - time(b.next_eligible_at) ||
        b.post_id - a.post_id,
    );
  } else if (sort === "next") {
    by.sort((a, b) => time(a.next_eligible_at) - time(b.next_eligible_at));
  } else if (sort === "recycles") {
    by.sort((a, b) => b.recycle_count - a.recycle_count || b.post_id - a.post_id);
  } else {
    by.sort((a, b) => time(b.published_time) - time(a.published_time));
  }
  return by;
}

/** "due now" / "in 3d" / "in 5h" for a next-eligible time. */
export function relativeEligible(iso: string | null, nowMs: number): string {
  if (!iso) return "";
  const diff = Date.parse(iso) - nowMs;
  if (Number.isNaN(diff)) return "";
  if (diff <= 0) return "due now";
  const hours = Math.round(diff / 3_600_000);
  if (hours < 1) return "in under an hour";
  if (hours < 48) return `in ${hours}h`;
  return `in ${Math.round(hours / 24)}d`;
}

/**
 * Planned part times for the series planner preview. Mirrors the
 * backend cursor math for a fresh series: first part at start (or
 * now+1h), then one cadence apart. Existing-series scheduling uses
 * the server preview instead (it knows the last scheduled part).
 */
export function plannedSeriesTimes(
  partCount: number,
  cadenceHours: number,
  startIso: string | null,
  nowMs: number,
): string[] {
  const start = startIso ? Date.parse(startIso) : nowMs + 3_600_000;
  if (Number.isNaN(start)) return [];
  const count = Math.max(0, Math.min(30, Math.floor(partCount) || 0));
  const cadence = Math.max(1, Math.min(720, cadenceHours || 24)) * 3_600_000;
  return Array.from({ length: count }, (_, i) =>
    new Date(start + i * cadence).toISOString(),
  );
}

/** Parts of an existing series that scheduling would still create. */
export function remainingPartCount(
  parts: { status: string }[],
): number {
  return parts.filter((p) =>
    ["planned", "canceled", "failed"].includes(p.status),
  ).length;
}
