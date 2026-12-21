"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { InstagramRetryButton } from "./InstagramRetryButton";
import { assertFutureSchedule, formatWhen, localInputToUtc, utcToLocalInput } from "@/lib/display-time";
import {
  addDays, addMonths, dateLabel, dayNumber, monthDates, rangeForDates,
  todayInZone, weekDates,
} from "@/lib/calendar-time";
import { Pager, SortHeader } from "@/components/FormKit";
import { DateTimePresets } from "@/components/DateTimePresets";
import { paginate, readPref, sortRows, writePref, type SortDir } from "@/lib/form-utils";
import { useUrlState, useUrlValueState } from "@/lib/url-state";
import {
  bulkNeedsConfirm, bulkPreviewSummary, cleanBulkResponse,
  filterCalendarItems, quickSelectIds, viewConflicts, type BulkResponse,
} from "@/lib/scheduler-ux";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

type CalendarItem = {
  id: number;
  revision: number;
  agent_id?: number;
  agent_name: string;
  page_id?: number;
  page_name: string;
  content: string;
  content_truncated?: boolean;
  content_type: string;
  post_status: string;
  approved: boolean;
  scheduled_time: string | null;
  published_time: string | null;
  local_date: string;
  local_time: string;
  movable: boolean;
  instagram_status?: string | null;
  conflicts_with: number[];
  hints: string[];
};
type QueueSlot = { agent_id: number; agent_name: string; times: string[]; timezone: string };
type CalendarFeed = {
  timezone: string;
  // Wave 46 summary feed: id -> name maps (items omit the names).
  agents?: Record<string, string>;
  pages?: Record<string, string>;
  items: CalendarItem[];
  queue_slots: QueueSlot[];
  conflict_window_minutes: number;
  truncated: boolean;
};
type Mode = "month" | "week";
type UndoMove = { id: number; previousIso: string; approved: boolean; revision: number };

// Wave 80: weekday names follow the UI language via Intl.
function weekdayNames(locale: string): string[] {
  const fmt = new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" });
  return Array.from({ length: 7 }, (_, i) =>
    fmt.format(new Date(Date.UTC(2026, 11, 20 + i))));
}

/**
 * Month/week content calendar (WAVE 3C). Dates and times are the account
 * timezone's wall clock (server-computed local_date/local_time). Desktop:
 * drag a post onto another day. Touch: tap a post to arm it, then tap the
 * target day. Keyboard (wave 10, proven with real chips): focus a post
 * chip and press ArrowLeft/ArrowRight to move it one day, ArrowUp/
 * ArrowDown one week (focus returns to the moved chip), or select it and
 * pick an exact time in the panel below. Moving keeps the time of day;
 * past times are rejected by the shared policy on both the client
 * (assertFutureSchedule) and the server (PATCH /posts/{id}) — a drop,
 * tap, or arrow-key move into the past is refused plainly and nothing
 * moves. Every successful move offers Undo (wave 11): it moves the
 * post back to its previous time with the new revision, unless that
 * time has itself passed, which is explained instead of attempted.
 */
export function ContentCalendar({ zone }: { zone: string }) {
  const [locale] = useLocale();
  // Wave 64: view + anchor date live in the URL (?view=week&date=
  // 2026-12-25) so a shared link / refresh / Back restores the exact
  // period instead of snapping to today. Defaults stay param-less
  // (month on desktop, today). Wave 26 phone default (week list —
  // the 7-column month grid at 390px gives ~48px cells) is the
  // param-less fallback, so Back to the opening entry on a phone
  // restores week, while an explicit ?view=month always wins.
  const [mode, setMode] = useUrlState<Mode>(
    "view", ["month", "week"], "month", {
      omitWhen: "month",
      fallback: () =>
        window.matchMedia("(max-width: 767px)").matches ? "week" : "month",
    });
  const todayAnchor = todayInZone(zone);
  const [anchor, setAnchor] = useUrlValueState(
    "date",
    (raw) => {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return null;
      const [y, m, d] = raw.split("-").map(Number);
      const probe = new Date(Date.UTC(y, m - 1, d));
      return probe.getUTCFullYear() === y && probe.getUTCMonth() === m - 1
        && probe.getUTCDate() === d ? raw : null;
    },
    todayAnchor, { omitWhen: todayAnchor });
  const [feed, setFeed] = useState<CalendarFeed | null>(null);
  const [dropped, setDropped] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [exactTime, setExactTime] = useState("");
  const [dragId, setDragId] = useState<number | null>(null);
  const [dropDate, setDropDate] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [undoMove, setUndoMove] = useState<UndoMove | null>(null);
  // Wave 13B bulk move: Ctrl/⌘-click (or Shift-click) movable chips to
  // build a selection, then shift them all in one request.
  const [bulkIds, setBulkIds] = useState<Set<number>>(new Set());
  const mutation = useRef(false);
  // Wave 17 agenda table (sortable/paginated list view of the same feed).
  const [agendaSort, setAgendaSort] = useState("time");
  const [agendaDir, setAgendaDir] = useState<SortDir>("asc");
  const [agendaPage, setAgendaPage] = useState(1);
  const [agendaPageSize, setAgendaPageSize] = useState(() =>
    typeof window === "undefined" ? 10 : readPref<number>("agentic:calendar:agenda:page-size", 10));
  const headingRef = useRef<HTMLHeadingElement>(null);
  // Wave 32: in-view search, bulk-move server preview (dry-run)
  // before applying, and exact-time conflict confirmation.
  const [query, setQuery] = useState("");
  const [bulkPreview, setBulkPreview] = useState<
    { minutes: number; preview: BulkResponse } | null>(null);
  const [exactConflict, setExactConflict] = useState<number[] | null>(null);
  const [nowMs, setNowMs] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => setNowMs(Date.now()), 0);
    return () => window.clearTimeout(timer);
  }, []);

  const dates = useMemo(
    () => (mode === "month" ? monthDates(anchor) : weekDates(anchor)),
    [mode, anchor],
  );
  const today = todayInZone(zone);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const params = new URLSearchParams(rangeForDates(dates, zone));
      // Wave 46: summary feed (120-char previews, empty/null keys
      // omitted) — normalize the omitted keys back so every render
      // path below keeps its non-optional shape.
      params.set("summary", "true");
      const raw: unknown = await apiGetJson("/calendar?" + params, { signal });
      // Wave 69: whole calendar payload wrong = honest error +
      // retry; bad post/slot rows drop + count, good rows render.
      if (!isRec(raw) || !Array.isArray(raw.items)) {
        throw new Error("The calendar could not be loaded — try again in a moment.");
      }
      const nameMap = (v: unknown) => {
        const out: Record<string, string> = {};
        if (isRec(v)) for (const [k, val] of Object.entries(v)) {
          if (typeof val === "string") out[k] = val.slice(0, 200);
        }
        return out;
      };
      const agents = nameMap(raw.agents);
      const pages = nameMap(raw.pages);
      const items = cleanRows(raw.items, (row) => {
        const id = idNum(row.id);
        const localDate = str(row.local_date, "", 20);
        if (id === null || !/^\d{4}-\d{2}-\d{2}$/.test(localDate)) return null;
        const agentId = idNum(row.agent_id) ?? undefined;
        const pageId = idNum(row.page_id) ?? undefined;
        const status = str(row.post_status, "draft", 50);
        const when = (v: unknown) => (typeof v === "string" ? v : null);
        return {
          id, revision: num(row.revision, 1), agent_id: agentId,
          agent_name: str(row.agent_name, "", 200)
            || (agentId !== undefined ? agents[String(agentId)] ?? "Agent" : "Agent"),
          page_id: pageId,
          page_name: str(row.page_name, "", 200)
            || (pageId !== undefined ? pages[String(pageId)] ?? "Page" : "Page"),
          content: str(row.content, "", 10000),
          content_truncated: bool(row.content_truncated),
          content_type: str(row.content_type, "text_post", 50),
          post_status: status, approved: bool(row.approved),
          scheduled_time: when(row.scheduled_time),
          published_time: when(row.published_time),
          local_date: localDate, local_time: str(row.local_time, "09:00", 20),
          movable: typeof row.movable === "boolean" ? row.movable
            : ["draft", "scheduled", "failed", "canceled"].includes(status),
          instagram_status: when(row.instagram_status),
          conflicts_with: Array.isArray(row.conflicts_with)
            ? row.conflicts_with.map((c) => idNum(c)).filter((c): c is number => c !== null)
            : [],
          hints: Array.isArray(row.hints)
            ? row.hints.filter((h): h is string => typeof h === "string")
              .map((h) => h.slice(0, 300))
            : [],
        } satisfies CalendarItem;
      }, (row) => row.id);
      const slots = cleanRows(raw.queue_slots, (row) => {
        const agentId = idNum(row.agent_id);
        if (agentId === null) return null;
        return {
          agent_id: agentId,
          agent_name: str(row.agent_name, agents[String(agentId)] ?? "Agent", 200),
          times: Array.isArray(row.times)
            ? row.times.filter((t): t is string => typeof t === "string")
              .map((t) => t.slice(0, 20))
            : [],
          timezone: str(row.timezone, zone, 60),
        } satisfies QueueSlot;
      }, (row) => row.agent_id);
      if (!signal?.aborted) {
        setNowMs(Date.now());
        setFeed({
          timezone: str(raw.timezone, zone, 60), agents, pages,
          items: items.rows, queue_slots: slots.rows,
          conflict_window_minutes: num(raw.conflict_window_minutes, 30),
          truncated: bool(raw.truncated),
        });
        setDropped(items.dropped + slots.dropped);
        setError("");
      }
    } catch (cause) {
      if (!signal?.aborted) {
        setError(cause instanceof Error ? cause.message : td(locale, "couldNotLoadCalendar", "Could not load the calendar."));
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [dates, zone, locale]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh]);

  const visibleItems = useMemo(
    () => filterCalendarItems(feed?.items ?? [], query),
    [feed, query],
  );
  const byDate = useMemo(() => {
    const grouped = new Map<string, CalendarItem[]>();
    for (const item of visibleItems) {
      grouped.set(item.local_date, [...(grouped.get(item.local_date) ?? []), item]);
    }
    return grouped;
  }, [visibleItems]);

  const selected = feed?.items.find((item) => item.id === selectedId) ?? null;

  const agendaKeys: Record<string, (item: CalendarItem) => string | number | null> = {
    time: (item) => item.scheduled_time || item.published_time,
    post: (item) => item.content,
    agent: (item) => item.agent_name,
    status: (item) => item.post_status,
  };
  const agenda = paginate(
    sortRows(visibleItems, agendaKeys[agendaSort] ?? agendaKeys.time, agendaDir),
    agendaPage, agendaPageSize,
  );
  const agendaHeader = (label: string, key: string) => (
    <SortHeader label={label} active={agendaSort === key} dir={agendaDir}
      onSort={() => {
        if (agendaSort === key) setAgendaDir(agendaDir === "asc" ? "desc" : "asc");
        else { setAgendaSort(key); setAgendaDir("asc"); }
        setAgendaPage(1);
      }} />
  );

  const reschedule = useCallback(async (
    item: { id: number; revision: number; approved: boolean; scheduled_time: string | null },
    iso: string,
    options?: { isUndo?: boolean },
  ) => {
    if (mutation.current) return;
    mutation.current = true;
    setBusy(true);
    setError("");
    try {
      assertFutureSchedule(iso);
      const rawUpdated: unknown = await apiPatchJson("/posts/" + item.id, {
        scheduled_time: iso, post_status: "scheduled", approved: item.approved,
        expected_revision: item.revision,
      });
      // Offer one-step undo back to the previous time. Undoing clears
      // the offer (no redo stack); a move with no previous time (a
      // draft being scheduled) has nothing to undo to.
      setUndoMove(!options?.isUndo && item.scheduled_time && item.scheduled_time !== iso
        ? {
            id: item.id, previousIso: item.scheduled_time,
            approved: item.approved,
            revision: (isRec(rawUpdated) ? idNum(rawUpdated.revision) : null)
              ?? item.revision + 1,
          }
        : null);
      setNotice(options?.isUndo
        ? td(locale, "postMovedBack", "Post #{id} moved back to {when} ({zone}).", { id: String(item.id), when: formatWhen(iso, zone), zone })
        : td(locale, "postMovedTo", "Post #{id} moved to {when} ({zone}).", { id: String(item.id), when: formatWhen(iso, zone), zone }) + (item.approved ? "" : " " + td(locale, "stillAwaitingApproval", "It is still awaiting approval.")));
      setSelectedId(null);
      await refresh();
      // Keyboard path: the refresh re-renders the chip, which would
      // drop focus to <body>. Put focus back on the moved chip (or
      // the calendar heading if it moved out of the visible range)
      // so arrow-key moves can continue without re-tabbing.
      window.setTimeout(() => {
        const chipEl = document.querySelector<HTMLElement>(
          `[data-calendar-post="${item.id}"]`);
        (chipEl ?? headingRef.current)?.focus();
      }, 0);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "couldNotReschedule", "Could not reschedule that post."));
    } finally {
      mutation.current = false;
      setBusy(false);
      setDragId(null);
      setDropDate(null);
    }
  }, [refresh, zone, locale]);

  function moveToDate(item: CalendarItem, date: string) {
    if (date === item.local_date) return;
    try {
      const iso = localInputToUtc(`${date}T${item.local_time}`, zone);
      // Past-move guard, stated plainly before any request: the post
      // stays where it is (the server enforces the same policy).
      // eslint-disable-next-line react-hooks/purity -- event handler, not render
      if (Date.parse(iso) <= Date.now()) {
        setError(`That time (${formatWhen(iso, zone)}) is in the past — post #${item.id} was not moved. Choose a future day.`);
        return;
      }
      void reschedule(item, iso);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "thatDayTimeInvalid", "That day and time is not valid."));
    }
  }

  function undoLastMove() {
    if (!undoMove || busy) return;
    if (Date.parse(undoMove.previousIso) <= Date.now()) {
      setError(`Post #${undoMove.id} cannot move back — its previous time (${formatWhen(undoMove.previousIso, zone)}) has already passed. Pick a new future time instead.`);
      setUndoMove(null);
      return;
    }
    void reschedule(
      {
        id: undoMove.id, revision: undoMove.revision,
        approved: undoMove.approved, scheduled_time: null,
      },
      undoMove.previousIso,
      { isUndo: true },
    );
  }

  async function applyBulkShift(minutes: number) {
    const ids = [...bulkIds];
    if (!ids.length || busy) return;
    setBusy(true); setError("");
    try {
      const data = cleanBulkResponse(await apiPostJson<unknown>(
        "/posts/bulk", { action: "shift", ids, shift_minutes: minutes }));
      const failed = data.results.filter((r) => !r.ok);
      setBulkIds(new Set(failed.map((r) => r.id)));
      setBulkPreview(null);
      setNotice(td(locale, "movedOfPosts", "Moved {done} of {total} posts", { done: String(data.succeeded), total: String(ids.length) })
        + (failed.length ? "; " + td(locale, "couldNotMoveCount", "{count} could not move: {list}", { count: String(failed.length), list: failed.map((r) => `#${r.id} ${r.error || ""}`).join(" · ") }) : ".")
        + (data.conflict_count
          ? " " + td(locale, "conflictCountNote", "{count} now sit within 30 minutes of another post for the same Page.", { count: String(data.conflict_count) })
          : ""));
      setUndoMove(null);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "couldNotMovePosts", "Could not move those posts."));
    } finally { setBusy(false); }
  }

  // Wave 32: preview a bulk move against the whole queue first
  // (server dry-run). Clean preview applies immediately; conflicts
  // or immovable posts stop for an explicit "Move anyway".
  async function bulkShift(minutes: number) {
    const ids = [...bulkIds];
    if (!ids.length || busy) return;
    setBusy(true); setError("");
    try {
      const preview = cleanBulkResponse(await apiPostJson<unknown>("/posts/bulk", {
        action: "shift", ids, shift_minutes: minutes, dry_run: true,
      }));
      if (!bulkNeedsConfirm(preview)) {
        setBusy(false);
        await applyBulkShift(minutes);
        return;
      }
      setBulkPreview({ minutes, preview });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : td(locale, "couldNotPreviewMove", "Could not preview that move."));
    } finally { setBusy(false); }
  }

  // Wave 32: approve/cancel the calendar selection in place instead
  // of scrolling to the queue workspace below.
  async function bulkAction(action: "approve" | "cancel") {
    const ids = [...bulkIds];
    if (!ids.length || busy) return;
    setBusy(true); setError("");
    try {
      const data = cleanBulkResponse(
        await apiPostJson<unknown>("/posts/bulk", { action, ids }));
      const failed = data.results.filter((r) => !r.ok);
      setBulkIds(new Set(failed.map((r) => r.id)));
      setBulkPreview(null);
      setNotice((action === "approve" ? td(locale, "approvedOfPosts", "Approved {done} of {total} posts", { done: String(data.succeeded), total: String(ids.length) }) : td(locale, "canceledOfPosts", "Canceled {done} of {total} posts", { done: String(data.succeeded), total: String(ids.length) }))
        + (failed.length ? "; " + td(locale, "couldNotCount", "{count} could not: {list}", { count: String(failed.length), list: failed.map((r) => `#${r.id} ${r.error || ""}`).join(" · ") }) : "."));
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : action === "approve" ? td(locale, "couldNotApprovePosts", "Could not approve those posts.") : td(locale, "couldNotCancelPosts", "Could not cancel those posts."));
    } finally { setBusy(false); }
  }

  function arm(item: CalendarItem) {
    if (selectedId === item.id) {
      setSelectedId(null);
      return;
    }
    setSelectedId(item.id);
    setExactConflict(null);
    setExactTime(item.scheduled_time ? utcToLocalInput(item.scheduled_time, zone) : "");
    setNotice(item.movable
      ? td(locale, "postSelectedNotice", "Post #{id} selected — choose another day to move it, drag it, or pick an exact time below.", { id: String(item.id) })
      : td(locale, "postCannotMoveNotice", "Post #{id} is {status} and cannot be moved.", { id: String(item.id), status: item.post_status }));
  }

  function step(direction: 1 | -1) {
    setAnchor(mode === "month" ? addMonths(anchor, direction) : addDays(anchor, 7 * direction));
    setSelectedId(null);
  }

  // Wave 26: swipe left/right on the grid = next/previous period, the
  // gesture every phone calendar trains. Touch only, mostly-horizontal
  // only, and it never starts on a post chip (chips keep tap-to-arm /
  // drag-to-move). Prev/Next buttons remain the explicit path.
  const swipeStart = useRef<{ x: number; y: number } | null>(null);
  const gridSwipe = {
    onTouchStart(event: React.TouchEvent) {
      if ((event.target as HTMLElement).closest("[data-calendar-post]")) {
        swipeStart.current = null;
        return;
      }
      const touch = event.touches[0];
      swipeStart.current = { x: touch.clientX, y: touch.clientY };
    },
    onTouchEnd(event: React.TouchEvent) {
      if (!swipeStart.current) return;
      const touch = event.changedTouches[0];
      const dx = touch.clientX - swipeStart.current.x;
      const dy = touch.clientY - swipeStart.current.y;
      swipeStart.current = null;
      if (Math.abs(dx) > 56 && Math.abs(dx) > Math.abs(dy) * 1.6) {
        step(dx < 0 ? 1 : -1);
      }
    },
  };

  const heading = mode === "month"
    ? dateLabel(anchor, "month", locale)
    : `${dateLabel(dates[0], "day", locale)} – ${dateLabel(dates[6], "day", locale)}`;

  const chip = (item: CalendarItem) => (
    <button
      key={item.id}
      type="button"
      data-calendar-post={item.id}
      draggable={item.movable && !busy}
      aria-keyshortcuts={item.movable ? "ArrowLeft ArrowRight ArrowUp ArrowDown" : undefined}
      onKeyDown={(event) => {
        if (!item.movable || busy || event.metaKey || event.ctrlKey || event.altKey) return;
        const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[event.key];
        if (delta === undefined) return;
        event.preventDefault();
        moveToDate(item, addDays(item.local_date, delta));
      }}
      onDragStart={(event) => {
        setDragId(item.id);
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", String(item.id));
      }}
      onDragEnd={() => { setDragId(null); setDropDate(null); }}
      onClick={(event) => {
        event.stopPropagation();
        if ((event.ctrlKey || event.metaKey || event.shiftKey) && item.movable) {
          setBulkIds((current) => {
            const next = new Set(current);
            if (next.has(item.id)) next.delete(item.id); else next.add(item.id);
            return next;
          });
          return;
        }
        arm(item);
      }}
      aria-pressed={selectedId === item.id || bulkIds.has(item.id)}
      aria-label={`Post ${item.id}, ${item.post_status}, ${item.local_time} on ${dateLabel(item.local_date, "full", locale)}${item.conflicts_with.length ? ", has a scheduling conflict" : ""}${item.movable ? ". Arrow keys move it: left/right one day, up/down one week" : ""}`}
      className={`calendar-chip block w-full min-w-0 rounded-lg border px-1.5 py-1 text-left text-[11px] leading-tight sm:px-2 sm:text-xs ${
        selectedId === item.id || bulkIds.has(item.id)
          ? "border-[var(--primary-border)] bg-[var(--primary-bg)] text-[var(--primary-text)]"
          : item.conflicts_with.length
            ? "border-[color-mix(in_srgb,var(--warning)_50%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)]"
            : "border-stroke bg-surface hover:bg-surface-2"
      } ${item.movable ? "cursor-grab active:cursor-grabbing" : "opacity-70"}`}
    >
      <span className="font-semibold">{item.local_time}</span>{" "}
      <span className="line-clamp-2 break-words">{item.content || item.content_type}</span>
      {item.conflicts_with.length ? (
        <span className="mt-0.5 block font-semibold text-warning">{td(locale, "conflictWord", "Conflict")}</span>
      ) : null}
      {!item.approved && item.movable ? (
        <span className="mt-0.5 block text-muted">{td(locale, "approvalNeeded", "Approval needed")}</span>
      ) : null}
      {item.instagram_status === "failed" ? (
        <span className="mt-0.5 block font-semibold text-warning">{td(locale, "instagramFailed", "Instagram failed")}</span>
      ) : null}
    </button>
  );

  const dayCell = (date: string, tall: boolean) => {
    const items = byDate.get(date) ?? [];
    const inMonth = mode === "week" || date.slice(0, 7) === anchor.slice(0, 7);
    const isDrop = dropDate === date && dragId !== null;
    return (
      <div
        key={date}
        onDragOver={(event) => {
          if (dragId === null) return;
          event.preventDefault();
          event.dataTransfer.dropEffect = "move";
          setDropDate(date);
        }}
        onDragLeave={() => setDropDate((current) => (current === date ? null : current))}
        onDrop={(event) => {
          event.preventDefault();
          const item = feed?.items.find((entry) => entry.id === dragId);
          if (item) moveToDate(item, date);
          setDragId(null);
          setDropDate(null);
        }}
        onClick={() => {
          if (selected?.movable && date !== selected.local_date) moveToDate(selected, date);
        }}
        className={`min-w-0 rounded-xl border p-1.5 sm:p-2 ${tall ? "min-h-28" : "min-h-20 sm:min-h-24"} ${
          isDrop ? "border-[var(--primary-border)] bg-[var(--primary-bg)]"
          : date === today ? "border-[var(--accent-2)]/60 bg-surface"
          : "border-stroke bg-surface/60"
        } ${inMonth ? "" : "border-dashed"} ${selected?.movable ? "cursor-pointer" : ""}`}
      >
        <div className={`mb-1 flex items-baseline justify-between gap-1 text-xs ${date === today ? "font-bold" : "text-muted"}`}>
          <span aria-hidden="true">{tall ? dateLabel(date, "day", locale) : dayNumber(date)}</span>
          <span className="sr-only">{dateLabel(date, "full", locale)}{date === today ? ` (${td(locale, "todayWord", "Today")})` : ""}</span>
          {items.length ? <span><span aria-hidden="true">{items.length}</span><span className="sr-only">{items.length} post{items.length === 1 ? "" : "s"}</span></span> : null}
        </div>
        <div className="space-y-1">{items.map(chip)}</div>
      </div>
    );
  };

  return (
    <section className="panel space-y-4" aria-label={td(locale, "contentCalendar", "Content calendar")}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">{td(locale, "contentCalendar", "Content calendar")}</h2>
          <p className="text-xs text-muted">{td(locale, "calendarHelp", "Times in {zone}. Ctrl/⌘-click posts to select several and move them together. Drag a post to another day, select it and then choose the target day, focus it and use the arrow keys (←/→ one day, ↑/↓ one week), or select it and use the exact-time field below.", { zone })}</p>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label={td(locale, "calendarView", "Calendar view")}>
          {(["month", "week"] as Mode[]).map((value) => (
            <button key={value} type="button" aria-pressed={mode === value}
              className={"action " + (mode === value ? "action-primary" : "")}
              onClick={() => { setMode(value); setSelectedId(null); }}>
              {value === "month" ? td(locale, "monthWord", "Month") : td(locale, "weekWord", "Week")}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <button type="button" className="action" onClick={() => step(-1)}
          aria-label={mode === "month" ? td(locale, "previousMonth", "Previous month") : td(locale, "previousWeek", "Previous week")}>{td(locale, "prevWord", "← Prev")}</button>
        <div className="order-first flex w-full items-center justify-center gap-2 sm:order-none sm:w-auto">
          <h3 ref={headingRef} tabIndex={-1} className="text-base font-semibold" aria-live="polite">{heading}</h3>
          <button type="button" className="action" onClick={() => { setAnchor(today); setSelectedId(null); }}>
            {td(locale, "todayWord", "Today")}
          </button>
        </div>
        <button type="button" className="action" onClick={() => step(1)}
          aria-label={mode === "month" ? td(locale, "nextMonth", "Next month") : td(locale, "nextWeek", "Next week")}>{td(locale, "nextWord", "Next →")}</button>
      </div>

      {feed?.queue_slots.length ? (
        <p className="text-xs text-muted">{td(locale, "queueSlots", "Queue slots: {slots} · Posts for the same Page within {minutes} minutes are flagged as conflicts.", { slots: feed.queue_slots.map((slot) => `${slot.agent_name} ${slot.times.join(", ")} (${slot.timezone})`).join(" · "), minutes: String(feed.conflict_window_minutes) })}</p>
      ) : null}
      {feed?.truncated ? (
        <p className="text-xs text-warning">{td(locale, "showingFirstPosts", "Showing the first {count} posts in this range.", { count: String(feed.items.length) })}</p>
      ) : null}
      {error ? <p role="alert" className="rounded-xl bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger">{error}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>{td(locale, "tryAgain", "Try again")}</button></p> : null}
      {dropped > 0 ? <p role="alert" className="rounded-xl bg-[color-mix(in_srgb,var(--warning)_9%,transparent)] p-3 text-sm text-warning">
        {droppedNote(dropped, "calendar post")}{" "}
        <button type="button" className="underline" onClick={() => void refresh()}>{td(locale, "tryAgain", "Try again")}</button></p> : null}
      {notice ? (
        <p role="status" className="flex flex-wrap items-center gap-2 text-sm text-success">
          <span>{notice}</span>
          {undoMove ? (
            <button type="button" className="action" disabled={busy} onClick={undoLastMove}>
              {td(locale, "undoMove", "Undo move")}
            </button>
          ) : null}
        </p>
      ) : null}
      {loading ? <p role="status" className="text-sm text-muted">{td(locale, "loadingCalendar", "Loading calendar…")}</p> : null}

      {feed && feed.items.length ? (
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="calendar-search">{td(locale, "searchPostsView", "Search posts in this view")}</label>
          <input id="calendar-search" type="search" value={query}
            onChange={(event) => { setQuery(event.target.value); setAgendaPage(1); }}
            onKeyDown={(event) => { if (event.key === "Escape") setQuery(""); }}
            placeholder={td(locale, "searchViewPh", "Search this view by text, agent, Page, status, #id…")}
            className="min-h-11 min-w-0 flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground" />
          {([
            ["conflicts", td(locale, "selectConflicts", "Select conflicts")],
            ["approval", td(locale, "selectApprovalNeeded", "Select approval needed")],
            ["overdue", td(locale, "selectOverdue", "Select overdue")],
          ] as const).map(([kind, label]) => {
            const ids = quickSelectIds(feed.items, kind, nowMs);
            return ids.length ? (
              <button key={kind} type="button" className="action" disabled={busy}
                onClick={() => { setBulkIds(new Set(ids)); setBulkPreview(null); }}>
                {label} ({ids.length})
              </button>
            ) : null;
          })}
          {query ? (
            <span className="text-xs text-muted" role="status">{td(locale, "showingOfInMode", "Showing {shown} of {total} in this {mode}", { shown: String(visibleItems.length), total: String(feed.items.length), mode: mode === "month" ? td(locale, "monthWord", "Month") : td(locale, "weekWord", "Week") })}</span>
          ) : null}
        </div>
      ) : null}

      {bulkIds.size ? (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-stroke bg-surface p-3" aria-label={td(locale, "bulkMove", "Bulk move")}>
          <span className="text-sm" role="status">{td(locale, "selectedCount", "{count} selected", { count: String(bulkIds.size) })}</span>
          {([["moveMinus7", -10080], ["moveMinus1", -1440], ["movePlus1", 1440], ["movePlus7", 10080]] as const).map(([key, mins]) => (
            <button key={key} type="button" className="action" disabled={busy}
              onClick={() => void bulkShift(mins)}>{key === "moveMinus7" ? td(locale, "moveMinus7", "Move −7 days") : key === "moveMinus1" ? td(locale, "moveMinus1", "Move −1 day") : key === "movePlus1" ? td(locale, "movePlus1", "Move +1 day") : td(locale, "movePlus7", "Move +7 days")}</button>
          ))}
          <button type="button" className="action" disabled={busy}
            onClick={() => setBulkIds(new Set((feed?.items ?? []).filter((i) => i.movable).map((i) => i.id)))}>
            {td(locale, "selectAllMovable", "Select all movable")}
          </button>
          <button type="button" className="action" disabled={busy}
            onClick={() => void bulkAction("approve")}>{td(locale, "approveSelected", "Approve selected")}</button>
          <button type="button" className="action" disabled={busy}
            onClick={() => void bulkAction("cancel")}>{td(locale, "cancelSelected", "Cancel selected")}</button>
          <button type="button" className="action" disabled={busy}
            onClick={() => { setBulkIds(new Set()); setBulkPreview(null); }}>
            {td(locale, "clearWord", "Clear")}
          </button>
          {bulkPreview ? (
            <div className="w-full space-y-2 rounded-lg border border-[color-mix(in_srgb,var(--warning)_50%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] p-3"
              role="alert">
              <p className="text-sm">{td(locale, "beforeMoving", "Before moving: {summary}", { summary: bulkPreviewSummary(bulkPreview.preview) })}</p>
              <ul className="space-y-1 text-xs text-muted">
                {bulkPreview.preview.results
                  .filter((r) => !r.ok || r.conflicts_with?.length)
                  .map((r) => (
                    <li key={r.id}>
                      Post #{r.id}: {r.ok
                        ? `would conflict with ${r.conflicts_with!.map((c) => `#${c}`).join(", ")}`
                        : r.error}
                    </li>
                  ))}
              </ul>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="action action-primary" disabled={busy}
                  onClick={() => void applyBulkShift(bulkPreview.minutes)}>
                  {td(locale, "moveAnyway", "Move anyway")}
                </button>
                <button type="button" className="action" disabled={busy}
                  onClick={() => setBulkPreview(null)}>
                  {td(locale, "keepTimes", "Keep times")}
                </button>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {mode === "month" ? (
        <>
          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-muted sm:gap-2 sm:text-xs" aria-hidden="true">
            {weekdayNames(locale).map((day) => (
              <span key={day}><span className="sm:hidden">{day[0]}</span><span className="hidden sm:inline">{day}</span></span>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1 sm:gap-2" {...gridSwipe}>
            {dates.map((date) => dayCell(date, false))}
          </div>
        </>
      ) : (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-7" {...gridSwipe}>
          {dates.map((date) => dayCell(date, true))}
        </div>
      )}

      {!loading && feed && !feed.items.length ? (
        <p className="flex flex-wrap items-center gap-3 text-sm text-muted">
          <span>{td(locale, "noScheduledInMode", "No scheduled posts in this {mode} yet.", { mode: mode === "month" ? td(locale, "monthWord", "Month") : td(locale, "weekWord", "Week") })}</span>
          <Link href="/studio?tab=manual" className="action action-primary min-h-11">{td(locale, "scheduleAPost", "Schedule a post")}</Link>
        </p>
      ) : null}
      {!loading && feed && feed.items.length > 0 && !visibleItems.length ? (
        <p className="text-sm text-muted" role="status">
          {td(locale, "noPostsMatchQuery", "No posts in this {mode} match “{query}”.", { mode: mode === "month" ? td(locale, "monthWord", "Month") : td(locale, "weekWord", "Week"), query })}{" "}
          <button type="button" className="inline-flex min-h-11 items-center underline" onClick={() => setQuery("")}>
            {td(locale, "showAll", "Show all")}
          </button>
        </p>
      ) : null}

      {feed && visibleItems.length ? (
        <details className="rounded-xl border border-stroke bg-surface">
          <summary className="flex min-h-11 cursor-pointer items-center px-4 py-2 text-sm font-medium">{td(locale, "agendaSummary", "Agenda list ({count} posts in this {mode}) — sort and page through them", { count: String(visibleItems.length), mode: mode === "month" ? td(locale, "monthWord", "Month") : td(locale, "weekWord", "Week") })}</summary>
          <div className="overflow-x-auto border-t border-stroke">
            <table className="w-full min-w-[640px] text-left text-sm">
              <caption className="sr-only">{td(locale, "agendaCaption", "Scheduled posts agenda. Activate a column heading to sort.")}</caption>
              <thead className="text-xs text-muted-2">
                <tr>
                  {agendaHeader(td(locale, "colTime", "Time"), "time")}
                  {agendaHeader(td(locale, "colPost", "Post"), "post")}
                  {agendaHeader(td(locale, "colAgent", "Agent"), "agent")}
                  {agendaHeader(td(locale, "colStatus", "Status"), "status")}
                </tr>
              </thead>
              <tbody className="divide-y divide-stroke">
                {agenda.rows.map((item) => (
                  <tr key={item.id} className="text-foreground/80">
                    <td data-label="Time" className="px-3 py-3 text-xs text-muted">
                      {formatWhen(item.published_time || item.scheduled_time, zone)}
                    </td>
                    <td data-label="Post" className="max-w-xs px-3 py-3">
                      <button type="button" className="block min-h-11 w-full text-left"
                        aria-label={td(locale, "openPostId", "Open post {id}", { id: String(item.id) })}
                        onClick={() => {
                          setSelectedId(item.id);
                          setExactTime(item.scheduled_time ? utcToLocalInput(item.scheduled_time, zone) : "");
                        }}>
                        <span className="line-clamp-2 break-words">#{item.id} {item.content || td(locale, "contentUnavailable", "Content unavailable")}</span>
                      </button>
                    </td>
                    <td data-label="Agent" className="px-3 py-3 text-xs text-muted">
                      {item.agent_name} · {item.page_name}
                    </td>
                    <td data-label="Status" className="px-3 py-3 text-xs text-muted">
                      {item.post_status}{item.approved ? "" : ` · ${td(locale, "approvalNeededLower", "approval needed")}`}
                      {item.conflicts_with.length
                        ? ` · conflict with ${item.conflicts_with.map((c) => `#${c}`).join(", ")}`
                        : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pager page={agenda.page} totalPages={agenda.totalPages} from={agenda.from}
            to={agenda.to} total={agenda.total} pageSize={agendaPageSize}
            onPage={setAgendaPage}
            onPageSize={(size) => {
              setAgendaPageSize(size);
              writePref("agentic:calendar:agenda:page-size", size);
              setAgendaPage(1);
            }} />
        </details>
      ) : null}

      {selected ? (
        <article className="space-y-3 rounded-xl border border-stroke bg-surface p-4" aria-label={td(locale, "postDetails", "Post {id} details", { id: String(selected.id) })}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="font-semibold">{td(locale, "postHashStatus", "Post #{id} · {status}", { id: String(selected.id), status: selected.post_status })}</h3>
              <p className="text-sm text-muted">
                {selected.agent_name} · {selected.page_name} ·{" "}
                {formatWhen(selected.published_time || selected.scheduled_time, zone)} ({zone})
              </p>
            </div>
            <button type="button" className="action" onClick={() => setSelectedId(null)}>{td(locale, "closeWord", "Close")}</button>
          </div>
          <p className="line-clamp-3 whitespace-pre-wrap break-words text-sm">{selected.content}</p>
          {selected.content_truncated ? (
            <p className="text-xs text-muted">{td(locale, "previewOnly", "Preview only — full text is in the queue below.")}</p>
          ) : null}
          {selected.conflicts_with.length ? (
            <p className="text-sm text-warning">
              Conflict: another post for this Page is within{" "}
              {feed?.conflict_window_minutes ?? 30} minutes (
              {selected.conflicts_with.map((c) => `#${c}`).join(", ")}).
            </p>
          ) : null}
          {selected.hints.length ? (
            <ul className="list-disc space-y-1 pl-5 text-sm text-warning">
              {selected.hints.map((hint) => <li key={hint}>{hint}</li>)}
            </ul>
          ) : null}
          {selected.movable ? (
            <div className="flex flex-wrap items-end gap-2">
              <div className="min-w-56 flex-1 text-sm">
                <label className="block">
                  {td(locale, "moveExactTime", "Move to exact time ({zone})", { zone })}
                  <input type="datetime-local" className="field mt-1" value={exactTime}
                    onChange={(event) => {
                      setExactTime(event.target.value);
                      setExactConflict(null);
                    }} />
                </label>
                <div className="mt-1.5">
                  <DateTimePresets value={exactTime} zone={zone} onPick={setExactTime} />
                </div>
              </div>
              <button type="button" className="action action-primary" disabled={!exactTime || busy}
                onClick={() => {
                  try {
                    const iso = localInputToUtc(exactTime, zone);
                    // Warn before landing on another post for the same
                    // Page (checked against this view; bulk moves use
                    // the server preview for the whole queue).
                    if (exactConflict === null) {
                      const hits = viewConflicts(
                        feed?.items ?? [], selected.id, selected.page_id, iso);
                      if (hits.length) {
                        setExactConflict(hits);
                        return;
                      }
                    }
                    setExactConflict(null);
                    void reschedule(selected, iso);
                  } catch (cause) {
                    setError(cause instanceof Error ? cause.message : td(locale, "chooseValidDateTime", "Choose a valid date and time."));
                  }
                }}>
                {exactConflict?.length ? td(locale, "moveAnyway", "Move anyway") : td(locale, "rescheduleWord", "Reschedule")}
              </button>
              {exactConflict?.length ? (
                <p className="w-full text-sm text-warning" role="alert">
                  That time is within 30 minutes of{" "}
                  {exactConflict.map((c) => `post #${c}`).join(", ")} for the
                  same Page (in this view). Press Move anyway to keep it, or
                  pick another time.
                </p>
              ) : null}
            </div>
          ) : (
            <p className="text-sm text-muted">{td(locale, "cannotMovePost", "This post can no longer be moved.")}</p>
          )}
          {selected.instagram_status === "failed" ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="status-pill border-[color-mix(in_srgb,var(--warning)_50%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] text-warning">{td(locale, "instagramFailed", "Instagram failed")}</span>
              <InstagramRetryButton
                postId={selected.id}
                onResult={(message, ok) => {
                  if (ok) { setNotice(message); setError(""); } else { setError(message); }
                  void refresh();
                }}
              />
              <span className="text-xs text-muted">{td(locale, "igRetryNote", "Facebook is live; only Instagram is retried.")}</span>
            </div>
          ) : null}
        </article>
      ) : null}
    </section>
  );
}
