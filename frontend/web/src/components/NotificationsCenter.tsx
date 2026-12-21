"use client";

import { ErrorRetry, ListSkeleton } from "@/components/Skeleton";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { formatWhen } from "@/lib/display-time";
import {
  AppNotification, KIND_LABELS, bulkMarkNotifications, fetchNotifications,
  markAllNotificationsRead, markNotificationRead, markNotificationUnread,
} from "@/lib/notifications";
import { SEVERITY_LABELS, toggleSelected } from "@/lib/ops-ux";
import { useStoredState } from "@/lib/nav-prefs";
import { SwipeActions } from "@/components/MobileKit";
import { droppedNote } from "@/lib/api-shape";
import { td } from "@/lib/i18n-deep";
import { t, type MessageKey } from "@/lib/i18n";
import { useLocale } from "@/components/useLocale";

const PAGE_SIZE = 50;

// Wave 80: kind/action labels reuse the chrome dictionary keys the
// bell already translates (lib/notifications KIND_LABELS and
// ops-ux notificationActionLabel stay English for other callers).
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












































/** Full notifications centre: search, severity/kind filters with
 * counts, select + bulk mark read/unread, undo a mark-read, page
 * through history. (Wave 3C base; Wave 37 actions/search.) */
export function NotificationsCenter({ zone }: { zone: string }) {
  const [locale] = useLocale();
  const [items, setItems] = useState<AppNotification[]>([]);
  const [unread, setUnread] = useState(0);
  const [unreadOnly, setUnreadOnly] = useStoredState("agentic:notifications:unread-only", false);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [kind, setKind] = useState("");
  const [severity, setSeverity] = useState("");
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [total, setTotal] = useState<number | null>(null);
  const [dropped, setDropped] = useState(0);
  const [kindCounts, setKindCounts] = useState<Record<string, number>>({});
  const [severityCounts, setSeverityCounts] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<Set<number>>(new Set());
  // Per-item busy: marking one read must not disable every other row.
  const [busyIds, setBusyIds] = useState<Set<number>>(new Set());
  const requestSeq = useRef(0);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [query]);

  const load = useCallback(async (nextOffset: number, append: boolean) => {
    const seq = ++requestSeq.current;
    setLoading(true);
    try {
      const data = await fetchNotifications(unreadOnly, PAGE_SIZE, nextOffset, kind,
        { severity, q: debouncedQuery });
      if (seq !== requestSeq.current) return; // a newer filter won
      setItems((current) => {
        if (!append) return data.items;
        const seen = new Set(current.map((item) => item.id));
        return [...current, ...data.items.filter((item) => !seen.has(item.id))];
      });
      setUnread(data.unread_count);
      setTotal(data.total ?? null);
      setDropped((cur) => (append ? cur + (data.dropped ?? 0) : (data.dropped ?? 0)));
      setKindCounts(data.kind_counts ?? {});
      setSeverityCounts(data.severity_counts ?? {});
      setOffset(nextOffset);
      setError("");
      if (!append) setSelected(new Set());
    } catch (cause) {
      if (seq === requestSeq.current) {
        setError(cause instanceof Error ? cause.message : t(locale, "couldNotLoadNotifications"));
      }
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [unreadOnly, kind, severity, debouncedQuery, locale]);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(0, false), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  const filtered = Boolean(kind || severity || debouncedQuery);

  function clearFilters() {
    setKind(""); setSeverity(""); setQuery(""); setDebouncedQuery("");
    setUnreadOnly(false);
  }

  async function setRead(item: AppNotification, read: boolean) {
    if (item.read === read || busyIds.has(item.id)) return;
    // Optimistic: the row flips instantly; a failure rolls the exact
    // snapshot back and surfaces the error.
    const snapshot = items;
    const snapshotUnread = unread;
    setItems((current) => unreadOnly && read
      ? current.filter((entry) => entry.id !== item.id)
      : current.map((entry) => (entry.id === item.id ? { ...entry, read } : entry)));
    setUnread((count) => Math.max(0, count + (read ? -1 : 1)));
    setBusyIds((cur) => new Set(cur).add(item.id));
    setNotice("");
    try {
      setUnread(read
        ? await markNotificationRead(item.id)
        : await markNotificationUnread(item.id));
      setNotice(read ? td(locale, "notifMarkedRead", "Marked read.") : td(locale, "notifMarkedUnread", "Marked unread — it is back in your unread list."));
    } catch (cause) {
      setItems(snapshot);
      setUnread(snapshotUnread);
      setError(cause instanceof Error ? cause.message
        : read ? t(locale, "couldNotMarkRead") : td(locale, "notifCouldNotMarkUnread", "Could not mark that unread."));
    } finally {
      setBusyIds((cur) => { const next = new Set(cur); next.delete(item.id); return next; });
    }
  }

  async function bulkSetRead(read: boolean) {
    const ids = [...selected];
    if (!ids.length || busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result = await bulkMarkNotifications(ids, read);
      setUnread(result.unread_count);
      setNotice((read ? td(locale, "notifBulkRead", "{count} notifications marked read.", { count: String(result.changed) }) : td(locale, "notifBulkUnread", "{count} notifications marked unread.", { count: String(result.changed) }))
        + (result.not_found ? " " + td(locale, "notifBulkGone", "{count} no longer exist.", { count: String(result.not_found) }) : ""));
      setSelected(new Set());
      await load(0, false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "notifCouldNotUpdate", "Could not update those notifications."));
    } finally {
      setBusy(false);
    }
  }

  async function readAll() {
    const snapshot = items;
    const snapshotUnread = unread;
    setItems((current) => (unreadOnly
      ? current.filter((item) => kind && item.kind !== kind)
      : current.map((item) => (!kind || item.kind === kind ? { ...item, read: true } : item))));
    setBusy(true); setNotice("");
    try {
      // Scoped to the active kind/severity/search so a filtered
      // "mark matching read" never touches rows outside the filter.
      setUnread(await markAllNotificationsRead(kind,
        { severity, q: debouncedQuery }));
      setNotice(filtered
        ? td(locale, "notifMatchingMarked", "Matching notifications marked read.")
        : td(locale, "notifAllMarked", "All notifications marked read."));
    } catch (cause) {
      setItems(snapshot);
      setUnread(snapshotUnread);
      setError(cause instanceof Error ? cause.message : t(locale, "couldNotMarkAllRead"));
    } finally {
      setBusy(false);
    }
  }

  const severityClass = (value: AppNotification["severity"]) =>
    value === "error" ? "text-danger" : value === "warning" ? "text-warning" : "text-success";
  const allShownSelected = items.length > 0 && items.every((item) => selected.has(item.id));

  return (
    <section className="space-y-4" aria-label={td(locale, "notifCentre", "Notifications centre")}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2" role="group" aria-label={td(locale, "notifFilter", "Notification filter")}>
          <button type="button" aria-pressed={!unreadOnly}
            className={"action min-h-11 " + (!unreadOnly ? "action-primary" : "")}
            onClick={() => setUnreadOnly(false)}>{td(locale, "notifAll", "All")}</button>
          <button type="button" aria-pressed={unreadOnly}
            className={"action min-h-11 " + (unreadOnly ? "action-primary" : "")}
            onClick={() => setUnreadOnly(true)}>{td(locale, "notifUnread", "Unread")}{unread ? ` (${unread})` : ""}</button>
        </div>
        <span className="flex flex-wrap gap-2">
          <button type="button" className="action min-h-11" disabled={loading}
            onClick={() => void load(0, false)}>
            {loading ? td(locale, "notifRefreshing", "Refreshing…") : td(locale, "notifRefresh", "Refresh")}
          </button>
          <button type="button" className="action min-h-11" disabled={!unread || busy}
            onClick={() => void readAll()}>
            {filtered ? td(locale, "notifMarkMatchingRead", "Mark matching read") : t(locale, "markAllRead")}
          </button>
        </span>
      </div>

      <label className="block text-sm">{td(locale, "notifSearch", "Search notifications")}
        <input type="search" className="field mt-1 min-h-11 w-full" value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") setQuery(""); }}
          placeholder={td(locale, "notifSearchPh", "Post title, problem, comment…")} />
      </label>

      <div className="flex flex-wrap gap-2" role="group" aria-label={td(locale, "notifSeverityFilter", "Notification severity filter")}>
        <button type="button" aria-pressed={!severity}
          className={"action min-h-11 " + (!severity ? "action-primary" : "")}
          onClick={() => setSeverity("")}>{td(locale, "notifAllSeverities", "All severities")}</button>
        {(Object.keys(SEVERITY_LABELS) as (keyof typeof SEVERITY_LABELS)[]).map((value) => (
          <button key={value} type="button" aria-pressed={severity === value}
            className={"action min-h-11 " + (severity === value ? "action-primary" : "")}
            onClick={() => setSeverity(severity === value ? "" : value)}>
            {value === "error" ? td(locale, "sevProblems", "Problems") : value === "warning" ? td(locale, "sevWarnings", "Warnings") : td(locale, "sevUpdates", "Updates")}{severityCounts[value] ? ` (${severityCounts[value]})` : ""}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label={td(locale, "notifKindFilter", "Notification kind filter")}>
        <button type="button" aria-pressed={!kind}
          className={"action min-h-11 " + (!kind ? "action-primary" : "")}
          onClick={() => setKind("")}>{td(locale, "notifAllKinds", "All kinds")}</button>
        {Object.entries(KIND_LABELS).map(([value, label]) => (
          <button key={value} type="button" aria-pressed={kind === value}
            className={"action min-h-11 " + (kind === value ? "action-primary" : "")}
            onClick={() => setKind(kind === value ? "" : value)}>
            {KIND_KEYS[value] ? t(locale, KIND_KEYS[value]) : label}{kindCounts[value] ? ` (${kindCounts[value]})` : ""}
          </button>
        ))}
      </div>

      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="status" className="text-sm text-warning">{droppedNote(dropped, "notification")}</p> : null}
      {error ? <ErrorRetry message={error} onRetry={() => void load(0, false)} /> : null}

      {items.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" checked={allShownSelected}
              onChange={() => setSelected(allShownSelected
                ? new Set() : new Set(items.map((item) => item.id)))} />
            {td(locale, "notifSelectShown", "Select shown")}
          </label>
          <span className="text-xs text-muted" role="status">
            {total === null ? td(locale, "notifShowing", "Showing {shown} notifications", { shown: String(items.length) }) : items.length >= total ? td(locale, "notifShowingAll", "Showing all {total} notifications", { total: String(total) }) : td(locale, "notifShowingOf", "Showing {shown} of {total} notifications", { shown: String(items.length), total: String(total) })}
            {selected.size ? ` · ${td(locale, "notifSelectedCount", "{count} selected", { count: String(selected.size) })}` : ""}
          </span>
          {selected.size ? (
            <>
              <button type="button" className="action min-h-11" disabled={busy}
                onClick={() => void bulkSetRead(true)}>
                {td(locale, "notifMarkSelectedRead", "Mark selected read")}
              </button>
              <button type="button" className="action min-h-11" disabled={busy}
                onClick={() => void bulkSetRead(false)}>
                {td(locale, "notifMarkSelectedUnread", "Mark selected unread")}
              </button>
              <button type="button" className="action min-h-11" disabled={busy}
                onClick={() => setSelected(new Set())}>
                {td(locale, "clearSelection", "Clear selection")}
              </button>
            </>
          ) : null}
        </div>
      ) : null}

      {loading && !items.length ? <ListSkeleton label={t(locale, "loadingNotifications")} /> : null}
      {!loading && !items.length && !error ? (
        <div className="panel space-y-3 text-sm text-muted">
          <p>{filtered
            ? td(locale, "notifNoneMatch", "No notifications match that search and filters.")
            : unreadOnly ? td(locale, "notifNoneUnread", "No unread notifications.")
            : td(locale, "notifNoneYet", "No notifications yet. Publish results, Instagram cross-post problems, comments needing a reply, daily-limit warnings and connection problems will appear here.")}</p>
          {filtered || unreadOnly ? (
            <button type="button" className="action min-h-11" onClick={clearFilters}>
              {td(locale, "clearSearchFilters", "Clear search and filters")}
            </button>
          ) : null}
        </div>
      ) : null}

      <ul className="cv-list space-y-2">
        {items.map((item) => (
          <li key={item.id}>
            {/* Swipe left reveals Mark read; tapping the tray commits
                (a swipe alone never does). Inline buttons stay for
                non-gesture use. */}
            <SwipeActions
              actionLabel={t(locale, "markRead")}
              disabled={item.read || busyIds.has(item.id)}
              onAction={() => void setRead(item, true)}
            >
            <div className={`panel !p-4 ${item.read ? "opacity-70" : ""}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <label className="flex min-h-11 shrink-0 items-center" aria-label={td(locale, "notifSelectAria", "Select notification: {title}", { title: item.title })}>
                <input type="checkbox" checked={selected.has(item.id)}
                  onChange={() => setSelected((cur) => toggleSelected(cur, item.id))} />
              </label>
              <div className="min-w-0 flex-1">
                <p className="break-words font-semibold">
                  <span className={`mr-2 text-xs font-bold uppercase ${severityClass(item.severity)}`}>
                    {KIND_KEYS[item.kind] ? t(locale, KIND_KEYS[item.kind]) : KIND_LABELS[item.kind] || item.kind}
                  </span>
                  {item.title}
                  {!item.read ? <span className="ml-2 text-xs text-success">{td(locale, "notifUnread", "Unread")}</span> : null}
                </p>
                {item.body ? <p className="mt-1 break-words text-sm text-muted">{item.body}</p> : null}
                <p className="mt-1 text-xs text-muted-2">{formatWhen(item.event_at, zone)} ({zone})</p>
              </div>
              <div className="flex shrink-0 flex-wrap gap-2">
                <Link href={item.href} onClick={() => void setRead(item, true)}
                  className="action min-h-11">
                  {t(locale, actionKey(item.kind, item.href))}
                </Link>
                <button type="button" className="action min-h-11" disabled={busyIds.has(item.id)}
                  aria-label={item.read ? td(locale, "notifMarkUnreadTitle", "Mark unread: {title}", { title: item.title }) : td(locale, "notifMarkReadTitle", "Mark read: {title}", { title: item.title })}
                  onClick={() => void setRead(item, !item.read)}>
                  {busyIds.has(item.id) ? td(locale, "saving", "Saving…") : item.read ? td(locale, "notifMarkUnread", "Mark unread") : t(locale, "markRead")}
                </button>
              </div>
            </div>
            </div>
            </SwipeActions>
          </li>
        ))}
      </ul>

      {(total !== null ? items.length < total : items.length >= PAGE_SIZE) ? (
        <button type="button" className="action min-h-11" disabled={loading}
          onClick={() => void load(offset + PAGE_SIZE, true)}>
          {loading ? t(locale, "loading") : total !== null ? td(locale, "loadMoreOf", "Load more ({shown} of {total})", { shown: String(items.length), total: String(total) }) : td(locale, "loadMore", "Load more")}
        </button>
      ) : null}
    </section>
  );
}
