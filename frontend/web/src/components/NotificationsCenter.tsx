"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { formatWhen } from "@/lib/display-time";
import {
  AppNotification, KIND_LABELS, fetchNotifications,
  markAllNotificationsRead, markNotificationRead,
} from "@/lib/notifications";

const PAGE_SIZE = 50;

/** Full notifications centre (WAVE 3C): filter unread, mark read one by
 * one or all at once, page through history. */
export function NotificationsCenter({ zone }: { zone: string }) {
  const [items, setItems] = useState<AppNotification[]>([]);
  const [unread, setUnread] = useState(0);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (nextOffset: number, onlyUnread: boolean, append: boolean) => {
    setLoading(true);
    try {
      const data = await fetchNotifications(onlyUnread, PAGE_SIZE, nextOffset);
      setItems((current) => (append ? [...current, ...data.items] : data.items));
      setUnread(data.unread_count);
      setOffset(nextOffset);
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load notifications.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(0, unreadOnly, false), 0);
    return () => window.clearTimeout(kickoff);
  }, [load, unreadOnly]);

  async function markRead(item: AppNotification) {
    if (item.read || busy) return;
    setBusy(true);
    try {
      setUnread(await markNotificationRead(item.id));
      setItems((current) => unreadOnly
        ? current.filter((entry) => entry.id !== item.id)
        : current.map((entry) => (entry.id === item.id ? { ...entry, read: true } : entry)));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not mark that read.");
    } finally {
      setBusy(false);
    }
  }

  async function readAll() {
    setBusy(true);
    try {
      await markAllNotificationsRead();
      setUnread(0);
      setItems((current) => (unreadOnly ? [] : current.map((item) => ({ ...item, read: true }))));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not mark notifications read.");
    } finally {
      setBusy(false);
    }
  }

  const severityClass = (severity: AppNotification["severity"]) =>
    severity === "error" ? "text-danger" : severity === "warning" ? "text-warning" : "text-success";

  return (
    <section className="space-y-4" aria-label="Notifications centre">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Notification filter">
          <button type="button" aria-pressed={!unreadOnly}
            className={"action " + (!unreadOnly ? "action-primary" : "")}
            onClick={() => setUnreadOnly(false)}>All</button>
          <button type="button" aria-pressed={unreadOnly}
            className={"action " + (unreadOnly ? "action-primary" : "")}
            onClick={() => setUnreadOnly(true)}>Unread{unread ? ` (${unread})` : ""}</button>
        </div>
        <button type="button" className="action" disabled={!unread || busy}
          onClick={() => void readAll()}>Mark all read</button>
      </div>

      {error ? <p role="alert" className="rounded-xl bg-rose-300/10 p-3 text-sm text-danger">{error}</p> : null}
      {loading && !items.length ? <p role="status" className="text-sm text-muted">Loading notifications…</p> : null}
      {!loading && !items.length && !error ? (
        <div className="panel text-sm text-muted">
          {unreadOnly ? "No unread notifications." :
            "No notifications yet. Publish results, Instagram cross-post problems, comments needing a reply, daily-limit warnings and connection problems will appear here."}
        </div>
      ) : null}

      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id}
            className={`panel !p-4 ${item.read ? "opacity-70" : ""}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p className="break-words font-semibold">
                  <span className={`mr-2 text-xs font-bold uppercase ${severityClass(item.severity)}`}>
                    {KIND_LABELS[item.kind] || item.kind}
                  </span>
                  {item.title}
                  {!item.read ? <span className="ml-2 text-xs text-success">Unread</span> : null}
                </p>
                {item.body ? <p className="mt-1 break-words text-sm text-muted">{item.body}</p> : null}
                <p className="mt-1 text-xs text-muted-2">{formatWhen(item.event_at, zone)} ({zone})</p>
              </div>
              <div className="flex shrink-0 flex-wrap gap-2">
                <Link href={item.href} onClick={() => void markRead(item)} className="action">
                  Open
                </Link>
                {!item.read ? (
                  <button type="button" className="action" disabled={busy}
                    onClick={() => void markRead(item)}>Mark read</button>
                ) : null}
              </div>
            </div>
          </li>
        ))}
      </ul>

      {items.length >= PAGE_SIZE ? (
        <button type="button" className="action" disabled={loading}
          onClick={() => void load(offset + PAGE_SIZE, unreadOnly, true)}>
          Load more
        </button>
      ) : null}
    </section>
  );
}
