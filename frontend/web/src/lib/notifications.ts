import { apiGetJson, apiPostJson, apiPrefetch } from "./api";
import { bool, cleanRows, idNum, isRec, num, numOrNull, str } from "./api-shape";

/** Wave 70: counts are clamped non-negative integers — a negative
 * or fractional unread count rendered as a badge is a lie. */
const count = (v: unknown): number => Math.max(0, Math.floor(num(v)));

export type AppNotification = {
  id: number;
  kind: string;
  severity: "info" | "warning" | "error";
  title: string;
  body: string;
  href: string;
  event_at: string;
  read: boolean;
};

export const NOTIFICATIONS_CHANGED = "notifications-changed";

function announce() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED));
  }
}

export type NotificationPage = {
  items: AppNotification[]; unread_count: number; total?: number;
  /** Wave 69: rows dropped for incomplete data (shown as a notice). */
  dropped?: number;
  kind_counts?: Record<string, number>;
  severity_counts?: Record<string, number>;
};

export async function fetchNotifications(
  unreadOnly = false, limit = 50, offset = 0, kind = "",
  filters: { severity?: string; q?: string } = {},
) {
  const params = new URLSearchParams({
    unread_only: String(unreadOnly), limit: String(limit), offset: String(offset),
  });
  if (kind) params.set("kind", kind);
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.q?.trim()) params.set("q", filters.q.trim());
  const raw: unknown = await apiGetJson("/notifications?" + params);
  // Wave 69: a wrong-shape page is an honest load error (bell/strip
  // show their retry); bad rows drop + count instead of crashing
  // every consumer of the feed.
  if (!isRec(raw) || !Array.isArray(raw.items)) {
    throw new Error("Notifications could not be loaded — try again in a moment.");
  }
  const counts = (v: unknown): Record<string, number> | undefined => {
    if (!isRec(v)) return undefined;
    const out: Record<string, number> = {};
    for (const [k, val] of Object.entries(v)) out[k] = count(val);
    return out;
  };
  const { rows, dropped } = cleanRows(raw.items, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    const severity = row.severity === "warning" || row.severity === "error"
      ? row.severity : "info";
    return {
      id, kind: str(row.kind, "update", 100), severity,
      title: str(row.title, "Notification", 300), body: str(row.body, "", 2000),
      // Local paths only: "//host" is protocol-relative (off-site)
      // and "/\host" is treated the same by some browsers.
      href: typeof row.href === "string" && row.href.startsWith("/")
        && !row.href.startsWith("//") && !row.href.startsWith("/\\")
        ? row.href.slice(0, 500) : "/notifications",
      event_at: str(row.event_at, "", 100), read: bool(row.read),
    } satisfies AppNotification;
  }, (row) => row.id);
  const total = numOrNull(raw.total);
  return {
    items: rows, unread_count: count(raw.unread_count),
    total: total !== null && total >= 0 ? Math.floor(total) : undefined,
    kind_counts: counts(raw.kind_counts),
    severity_counts: counts(raw.severity_counts),
    dropped,
  };
}

/** Warm the bell dropdown list on hover intent (Wave 21). The path
 * must match fetchNotifications(false, 20, 0) exactly to be consumed. */
export function prefetchNotifications(): void {
  apiPrefetch("/notifications?unread_only=false&limit=20&offset=0");
}

export async function fetchUnreadCount(): Promise<number> {
  const data: unknown = await apiGetJson("/notifications/unread-count");
  return isRec(data) ? count(data.unread_count) : 0;
}

export async function markNotificationRead(id: number): Promise<number> {
  const data: unknown = await apiPostJson(`/notifications/${id}/read`, {});
  announce();
  return isRec(data) ? count(data.unread_count) : 0;
}

export async function markAllNotificationsRead(
  kind = "", filters: { severity?: string; q?: string } = {},
): Promise<number> {
  const body: Record<string, string> = {};
  if (kind) body.kind = kind;
  if (filters.severity) body.severity = filters.severity;
  if (filters.q?.trim()) body.q = filters.q.trim();
  const data: unknown = await apiPostJson("/notifications/read-all", body);
  announce();
  return isRec(data) ? count(data.unread_count) : 0;
}

export async function markNotificationUnread(id: number): Promise<number> {
  const data: unknown = await apiPostJson(`/notifications/${id}/unread`, {});
  announce();
  return isRec(data) ? count(data.unread_count) : 0;
}

/** Wave 37 bulk mark read/unread for a selected set (one call). */
export async function bulkMarkNotifications(
  ids: number[], read: boolean,
): Promise<{ changed: number; not_found: number; unread_count: number }> {
  const data: unknown = await apiPostJson("/notifications/bulk-read", { ids, read });
  announce();
  const rec = isRec(data) ? data : {};
  return {
    changed: count(rec.changed), not_found: count(rec.not_found),
    unread_count: count(rec.unread_count),
  };
}

export const KIND_LABELS: Record<string, string> = {
  publish_success: "Published",
  publish_failed: "Publishing problem",
  instagram_crosspost_failed: "Instagram cross-post",
  instagram_crosspost_published: "Instagram cross-post",
  comment_needs_reply: "Comment",
  quota: "Quota",
  token_issue: "Connection",
};
