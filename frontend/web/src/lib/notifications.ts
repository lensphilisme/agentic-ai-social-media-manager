import { apiGetJson, apiPostJson } from "./api";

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

export async function fetchNotifications(unreadOnly = false, limit = 50, offset = 0) {
  const params = new URLSearchParams({
    unread_only: String(unreadOnly), limit: String(limit), offset: String(offset),
  });
  return apiGetJson<{ items: AppNotification[]; unread_count: number }>(
    "/notifications?" + params,
  );
}

export async function fetchUnreadCount(): Promise<number> {
  const data = await apiGetJson<{ unread_count: number }>("/notifications/unread-count");
  return data.unread_count;
}

export async function markNotificationRead(id: number): Promise<number> {
  const data = await apiPostJson<{ unread_count: number }>(`/notifications/${id}/read`, {});
  announce();
  return data.unread_count;
}

export async function markAllNotificationsRead(): Promise<void> {
  await apiPostJson("/notifications/read-all", {});
  announce();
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
