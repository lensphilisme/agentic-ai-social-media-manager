"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { formatWhen } from "@/lib/display-time";
import {
  AppNotification, KIND_LABELS, NOTIFICATIONS_CHANGED, fetchNotifications,
  fetchUnreadCount, markAllNotificationsRead, markNotificationRead,
} from "@/lib/notifications";

/** Header bell with unread badge (WAVE 3C). Polls the unread count every
 * minute and on focus; the dropdown lists the latest notifications, marks
 * them read, and links to the full centre. Theme tokens only, so it works
 * in light and dark; the panel is viewport-width-capped on mobile. */
export function NotificationBell({ zone }: { zone: string }) {
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<AppNotification[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [loading, setLoading] = useState(false);

  const refreshCount = useCallback(async () => {
    try {
      setUnread(await fetchUnreadCount());
    } catch { /* badge is best-effort; the centre page surfaces errors */ }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void refreshCount(), 0);
    const timer = window.setInterval(() => void refreshCount(), 60000);
    const onFocus = () => void refreshCount();
    window.addEventListener("focus", onFocus);
    window.addEventListener(NOTIFICATIONS_CHANGED, onFocus);
    return () => {
      window.clearTimeout(kickoff);
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      window.removeEventListener(NOTIFICATIONS_CHANGED, onFocus);
    };
  }, [refreshCount]);

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: MouseEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setOpen(false); trigger.current?.focus(); }
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next) return;
    setError("");
    setLoading(true);
    try {
      const data = await fetchNotifications(false, 20, 0);
      setItems(data.items);
      setUnread(data.unread_count);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }

  async function openItem(item: AppNotification) {
    setOpen(false);
    if (!item.read) {
      try {
        setUnread(await markNotificationRead(item.id));
      } catch { /* navigation still proceeds */ }
    }
  }

  async function readAll() {
    setBusy(true);
    try {
      await markAllNotificationsRead();
      setItems((current) => current.map((item) => ({ ...item, read: true })));
      setUnread(0);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not mark notifications read.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative" ref={root} onBlur={(e) => {
      // Tabbing away closes the panel so it never covers the element
      // that just received focus.
      if (open && !e.currentTarget.contains(e.relatedTarget as Node)) setOpen(false);
    }}>
      <button
        ref={trigger}
        type="button"
        className="action relative !px-3"
        aria-expanded={open}
        aria-controls={open ? "notifications-panel" : undefined}
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        onClick={() => void toggle()}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unread > 0 ? (
          <span className="absolute -right-1.5 -top-1.5 flex min-h-5 min-w-5 items-center justify-center rounded-full bg-rose-600 px-1 text-[11px] font-bold text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          id="notifications-panel"
          role="region"
          aria-label="Notifications"
          className="fixed inset-x-4 top-16 z-50 max-h-[70dvh] overflow-y-auto rounded-2xl border border-stroke bg-popover p-3 text-left shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-[calc(100%+0.5rem)] sm:w-[min(92vw,24rem)]"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">
              Notifications{unread ? ` · ${unread} unread` : ""}
            </h2>
            <button type="button" className="action !px-2 !py-1 text-xs"
              disabled={!unread || busy} onClick={() => void readAll()}>
              Mark all read
            </button>
          </div>
          {error ? <p role="alert" className="p-2 text-sm text-danger">{error}</p> : null}
          {loading ? <p role="status" className="p-2 text-sm text-muted">Loading notifications…</p> : null}
          {!error && !loading && !items.length ? (
            <p className="p-2 text-sm text-muted">
              Nothing yet. Publish results, Instagram cross-post problems, comments
              needing a reply, daily-limit warnings and connection problems will appear here.
            </p>
          ) : null}
          <ul className="space-y-1">
            {items.map((item) => (
              <li key={item.id}>
                <Link
                  href={item.href}
                  onClick={() => void openItem(item)}
                  className={`block rounded-xl px-3 py-2 hover:bg-surface-2 ${item.read ? "opacity-65" : "bg-surface"}`}
                >
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="min-w-0 break-words text-sm font-semibold">{item.title}</span>
                    {!item.read ? (
                      <><span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-2)]" aria-hidden="true" /><span className="sr-only">(unread)</span></>
                    ) : null}
                  </span>
                  {item.body ? (
                    <span className="mt-0.5 line-clamp-2 block break-words text-xs text-muted">{item.body}</span>
                  ) : null}
                  <span className="mt-1 block text-[11px] text-muted-2">
                    {KIND_LABELS[item.kind] || item.kind} · {formatWhen(item.event_at, zone)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
          <Link href="/notifications" onClick={() => setOpen(false)}
            className="mt-2 flex min-h-11 items-center justify-center rounded-xl border border-stroke text-sm hover:bg-surface-2">
            View all notifications
          </Link>
        </div>
      ) : null}
    </div>
  );
}
