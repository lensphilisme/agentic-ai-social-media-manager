"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { formatWhen } from "@/lib/display-time";
import { t, type MessageKey } from "@/lib/i18n";
import { useLocale } from "./useLocale";
import {
  AppNotification, NOTIFICATIONS_CHANGED, fetchNotifications,
  fetchUnreadCount, markAllNotificationsRead, markNotificationRead, prefetchNotifications,
} from "@/lib/notifications";

/** Wave 55: kind + action labels localize here (mirrors the English
 *  KIND_LABELS / notificationActionLabel logic in lib, which other
 *  surfaces still use). Item title/body come from the backend and
 *  stay as sent. */
const KIND_KEYS: Record<string, MessageKey> = {
  publish_success: "published",
  publish_failed: "kindPublishProblem",
  instagram_crosspost_failed: "kindInstagramCrossPost",
  instagram_crosspost_published: "kindInstagramCrossPost",
  comment_needs_reply: "kindComment",
  quota: "kindDailyLimit",
  token_issue: "kindConnection",
};

function actionKey(kind: string, href: string): MessageKey {
  if (kind === "comment_needs_reply" || href.startsWith("/comments")) return "openComments";
  if (kind === "token_issue" || href.startsWith("/pages")) return "reconnectPage";
  if (kind === "quota" || href.startsWith("/account")) return "seeLimits";
  if (href.startsWith("/scheduler")) return "openCalendar";
  if (href.startsWith("/activity")) return "openActivity";
  if (href.startsWith("/studio")) return "openPost";
  if (href.startsWith("/agents")) return "openAgents";
  return "open";
}

/** Header bell with unread badge (WAVE 3C). Polls the unread count every
 * minute and on focus; the dropdown lists the latest notifications, marks
 * them read, and links to the full centre. Theme tokens only, so it works
 * in light and dark; the panel is viewport-width-capped on mobile. */
export function NotificationBell({ zone, initialOpen = false }: { zone: string; initialOpen?: boolean }) {
  const [locale] = useLocale();
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(initialOpen);
  const [items, setItems] = useState<AppNotification[]>([]);
  const [dropped, setDropped] = useState(0);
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
    // Wave 21: no polling a hidden tab (battery + rate-limit budget);
    // the focus/visibility refresh below catches up on return.
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void refreshCount();
    }, 60000);
    const onFocus = () => void refreshCount();
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onFocus);
    window.addEventListener(NOTIFICATIONS_CHANGED, onFocus);
    return () => {
      window.clearTimeout(kickoff);
      window.clearInterval(timer);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onFocus);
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

  // Wave 71: DeferredBell mounts this with initialOpen when the
  // placeholder was clicked before the chunk loaded — fetch the
  // list the same way toggle() would have.
  const initialLoad = useRef(false);
  useEffect(() => {
    if (!initialOpen || initialLoad.current) return;
    initialLoad.current = true;
    trigger.current?.focus();
    setLoading(true);
    fetchNotifications(false, 20, 0)
      .then((data) => {
        setItems(data.items);
        setDropped(data.dropped ?? 0);
        setUnread(data.unread_count);
      })
      .catch((cause) => {
        setError(cause instanceof Error ? cause.message : t(locale, "couldNotLoadNotifications"));
      })
      .finally(() => setLoading(false));
    // Mount-only: locale is read for the error string at load time.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialOpen]);

  async function toggle() {
    const next = !open;
    setOpen(next);
    if (!next) return;
    setError("");
    setLoading(true);
    try {
      const data = await fetchNotifications(false, 20, 0);
      setItems(data.items);
      setDropped(data.dropped ?? 0);
      setUnread(data.unread_count);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : t(locale, "couldNotLoadNotifications"));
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

  async function markOne(item: AppNotification) {
    const snapshot = items;
    const snapshotUnread = unread;
    setItems((current) => current.map((entry) =>
      entry.id === item.id ? { ...entry, read: true } : entry));
    setUnread((count) => Math.max(0, count - 1));
    try {
      setUnread(await markNotificationRead(item.id));
    } catch (cause) {
      setItems(snapshot);
      setUnread(snapshotUnread);
      setError(cause instanceof Error ? cause.message : t(locale, "couldNotMarkRead"));
    }
  }

  async function readAll() {
    const snapshot = items;
    const snapshotUnread = unread;
    setItems((current) => current.map((item) => ({ ...item, read: true })));
    setUnread(0);
    setBusy(true);
    try {
      await markAllNotificationsRead();
    } catch (cause) {
      setItems(snapshot);
      setUnread(snapshotUnread);
      setError(cause instanceof Error ? cause.message : t(locale, "couldNotMarkAllRead"));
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
        aria-label={unread ? t(locale, "notificationsUnread", { count: String(unread) }) : t(locale, "notifications")}
        onMouseEnter={() => prefetchNotifications()}
        onClick={() => void toggle()}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
          <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
        </svg>
        {unread > 0 ? (
          <span className="absolute -right-1.5 -top-1.5 flex min-h-5 min-w-5 items-center justify-center rounded-full bg-[var(--danger)] px-1 text-[11px] font-bold text-[var(--background)]">
            {unread > 99 ? "99+" : unread}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          id="notifications-panel"
          role="region"
          aria-label={t(locale, "notifications")}
          className="fixed inset-x-4 top-16 z-50 max-h-[70dvh] overflow-y-auto rounded-2xl border border-stroke bg-popover p-3 text-left shadow-xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-[calc(100%+0.5rem)] sm:w-[min(92vw,24rem)]"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold">
              {t(locale, "notifications")}{unread ? ` · ${t(locale, "unreadSuffix", { count: String(unread) })}` : ""}
            </h2>
            <button type="button" className="action !px-2 !py-1 text-xs"
              disabled={!unread || busy} onClick={() => void readAll()}>
              {t(locale, "markAllRead")}
            </button>
          </div>
          {error ? <p role="alert" className="p-2 text-sm text-danger">{error}</p> : null}
          {dropped > 0 ? (
            <p role="status" className="p-2 text-sm text-warning">
              {dropped} notification{dropped === 1 ? "" : "s"} could not be shown because
              {dropped === 1 ? " its" : " their"} data was incomplete.
            </p>
          ) : null}
          {loading ? <p role="status" className="p-2 text-sm text-muted">{t(locale, "loadingNotifications")}</p> : null}
          {!error && !loading && !items.length ? (
            <p className="p-2 text-sm text-muted">{t(locale, "notificationsEmpty")}</p>
          ) : null}
          <ul className="space-y-1">
            {items.map((item) => (
              <li key={item.id} className="flex items-stretch gap-1">
                <Link
                  href={item.href}
                  aria-label={`${t(locale, actionKey(item.kind, item.href))}: ${item.title}`}
                  onClick={() => void openItem(item)}
                  className={`block min-w-0 flex-1 rounded-xl px-3 py-2 hover:bg-surface-2 ${item.read ? "opacity-65" : "bg-surface"}`}
                >
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="min-w-0 break-words text-sm font-semibold">{item.title}</span>
                    {!item.read ? (
                      <><span className="h-2 w-2 shrink-0 rounded-full bg-[var(--accent-2)]" aria-hidden="true" /><span className="sr-only">{t(locale, "unreadSr")}</span></>
                    ) : null}
                  </span>
                  {item.body ? (
                    <span className="mt-0.5 line-clamp-2 block break-words text-xs text-muted">{item.body}</span>
                  ) : null}
                  <span className="mt-1 block text-[11px] text-muted-2">
                    {KIND_KEYS[item.kind] ? t(locale, KIND_KEYS[item.kind]) : item.kind} · {formatWhen(item.event_at, zone)}
                  </span>
                </Link>
                {!item.read ? (
                  <button type="button"
                    className="action min-h-11 shrink-0 self-center !px-2 text-xs"
                    aria-label={t(locale, "markReadAria", { title: item.title })}
                    onClick={() => void markOne(item)}>
                    {t(locale, "markRead")}
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
          <Link href="/notifications" onClick={() => setOpen(false)}
            className="mt-2 flex min-h-11 items-center justify-center rounded-xl border border-stroke text-sm hover:bg-surface-2">
            {t(locale, "viewAllNotifications")}
          </Link>
        </div>
      ) : null}
    </div>
  );
}
