"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import { InstagramRetryButton } from "./InstagramRetryButton";
import { assertFutureSchedule, formatWhen, localInputToUtc, utcToLocalInput } from "@/lib/display-time";
import {
  addDays, addMonths, dateLabel, dayNumber, monthDates, rangeForDates,
  todayInZone, weekDates,
} from "@/lib/calendar-time";

type CalendarItem = {
  id: number;
  revision: number;
  agent_name: string;
  page_name: string;
  content: string;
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
  items: CalendarItem[];
  queue_slots: QueueSlot[];
  conflict_window_minutes: number;
  truncated: boolean;
};
type Mode = "month" | "week";
type UndoMove = { id: number; previousIso: string; approved: boolean; revision: number };

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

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
  const [mode, setMode] = useState<Mode>("month");
  const [anchor, setAnchor] = useState(() => todayInZone(zone));
  const [feed, setFeed] = useState<CalendarFeed | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [exactTime, setExactTime] = useState("");
  const [dragId, setDragId] = useState<number | null>(null);
  const [dropDate, setDropDate] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [undoMove, setUndoMove] = useState<UndoMove | null>(null);
  const mutation = useRef(false);
  const headingRef = useRef<HTMLHeadingElement>(null);

  const dates = useMemo(
    () => (mode === "month" ? monthDates(anchor) : weekDates(anchor)),
    [mode, anchor],
  );
  const today = todayInZone(zone);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const params = new URLSearchParams(rangeForDates(dates, zone));
      const data = await apiGetJson<CalendarFeed>("/calendar?" + params, { signal });
      if (!signal?.aborted) {
        setFeed(data);
        setError("");
      }
    } catch (cause) {
      if (!signal?.aborted) {
        setError(cause instanceof Error ? cause.message : "Could not load the calendar.");
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [dates, zone]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh]);

  const byDate = useMemo(() => {
    const grouped = new Map<string, CalendarItem[]>();
    for (const item of feed?.items ?? []) {
      grouped.set(item.local_date, [...(grouped.get(item.local_date) ?? []), item]);
    }
    return grouped;
  }, [feed]);

  const selected = feed?.items.find((item) => item.id === selectedId) ?? null;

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
      const updated = await apiPatchJson<{ revision?: number }>("/posts/" + item.id, {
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
            revision: updated?.revision ?? item.revision + 1,
          }
        : null);
      setNotice(options?.isUndo
        ? `Post #${item.id} moved back to ${formatWhen(iso, zone)} (${zone}).`
        : `Post #${item.id} moved to ${formatWhen(iso, zone)} (${zone}).${item.approved ? "" : " It is still awaiting approval."}`);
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
      setError(cause instanceof Error ? cause.message : "Could not reschedule that post.");
    } finally {
      mutation.current = false;
      setBusy(false);
      setDragId(null);
      setDropDate(null);
    }
  }, [refresh, zone]);

  function moveToDate(item: CalendarItem, date: string) {
    if (date === item.local_date) return;
    try {
      const iso = localInputToUtc(`${date}T${item.local_time}`, zone);
      // Past-move guard, stated plainly before any request: the post
      // stays where it is (the server enforces the same policy).
      if (Date.parse(iso) <= Date.now()) {
        setError(`That time (${formatWhen(iso, zone)}) is in the past — post #${item.id} was not moved. Choose a future day.`);
        return;
      }
      void reschedule(item, iso);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "That day and time is not valid.");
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

  function arm(item: CalendarItem) {
    if (selectedId === item.id) {
      setSelectedId(null);
      return;
    }
    setSelectedId(item.id);
    setExactTime(item.scheduled_time ? utcToLocalInput(item.scheduled_time, zone) : "");
    setNotice(item.movable
      ? `Post #${item.id} selected — choose another day to move it, drag it, or pick an exact time below.`
      : `Post #${item.id} is ${item.post_status} and cannot be moved.`);
  }

  function step(direction: 1 | -1) {
    setAnchor((current) => (mode === "month" ? addMonths(current, direction) : addDays(current, 7 * direction)));
    setSelectedId(null);
  }

  const heading = mode === "month"
    ? dateLabel(anchor, "month")
    : `${dateLabel(dates[0])} – ${dateLabel(dates[6])}`;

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
      onClick={(event) => { event.stopPropagation(); arm(item); }}
      aria-pressed={selectedId === item.id}
      aria-label={`Post ${item.id}, ${item.post_status}, ${item.local_time} on ${dateLabel(item.local_date, "full")}${item.conflicts_with.length ? ", has a scheduling conflict" : ""}${item.movable ? ". Arrow keys move it: left/right one day, up/down one week" : ""}`}
      className={`block w-full min-w-0 rounded-lg border px-1.5 py-1 text-left text-[11px] leading-tight sm:px-2 sm:text-xs ${
        selectedId === item.id
          ? "border-[var(--primary-border)] bg-[var(--primary-bg)] text-[var(--primary-text)]"
          : item.conflicts_with.length
            ? "border-amber-400/50 bg-amber-400/10"
            : "border-stroke bg-surface hover:bg-surface-2"
      } ${item.movable ? "cursor-grab active:cursor-grabbing" : "opacity-70"}`}
    >
      <span className="font-semibold">{item.local_time}</span>{" "}
      <span className="line-clamp-2 break-words">{item.content || item.content_type}</span>
      {item.conflicts_with.length ? (
        <span className="mt-0.5 block font-semibold text-warning">Conflict</span>
      ) : null}
      {!item.approved && item.movable ? (
        <span className="mt-0.5 block text-muted">Approval needed</span>
      ) : null}
      {item.instagram_status === "failed" ? (
        <span className="mt-0.5 block font-semibold text-warning">Instagram failed</span>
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
          <span aria-hidden="true">{tall ? dateLabel(date) : dayNumber(date)}</span>
          <span className="sr-only">{dateLabel(date, "full")}{date === today ? " (today)" : ""}</span>
          {items.length ? <span><span aria-hidden="true">{items.length}</span><span className="sr-only">{items.length} post{items.length === 1 ? "" : "s"}</span></span> : null}
        </div>
        <div className="space-y-1">{items.map(chip)}</div>
      </div>
    );
  };

  return (
    <section className="panel space-y-4" aria-label="Content calendar">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Content calendar</h2>
          <p className="text-xs text-muted">
            Times in {zone}. Drag a post to another day, select it and then choose the target day, focus it and use the arrow keys (←/→ one day, ↑/↓ one week), or select it and use the exact-time field below.
          </p>
        </div>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Calendar view">
          {(["month", "week"] as Mode[]).map((value) => (
            <button key={value} type="button" aria-pressed={mode === value}
              className={"action " + (mode === value ? "action-primary" : "")}
              onClick={() => { setMode(value); setSelectedId(null); }}>
              {value === "month" ? "Month" : "Week"}
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <button type="button" className="action" onClick={() => step(-1)}
          aria-label={mode === "month" ? "Previous month" : "Previous week"}>← Prev</button>
        <div className="order-first flex w-full items-center justify-center gap-2 sm:order-none sm:w-auto">
          <h3 ref={headingRef} tabIndex={-1} className="text-base font-semibold" aria-live="polite">{heading}</h3>
          <button type="button" className="action" onClick={() => { setAnchor(today); setSelectedId(null); }}>
            Today
          </button>
        </div>
        <button type="button" className="action" onClick={() => step(1)}
          aria-label={mode === "month" ? "Next month" : "Next week"}>Next →</button>
      </div>

      {feed?.queue_slots.length ? (
        <p className="text-xs text-muted">
          Queue slots: {feed.queue_slots.map((slot) =>
            `${slot.agent_name} ${slot.times.join(", ")} (${slot.timezone})`).join(" · ")}
          {" "}· Posts for the same Page within {feed.conflict_window_minutes} minutes are flagged as conflicts.
        </p>
      ) : null}
      {feed?.truncated ? (
        <p className="text-xs text-warning">Showing the first {feed.items.length} posts in this range.</p>
      ) : null}
      {error ? <p role="alert" className="rounded-xl bg-rose-300/10 p-3 text-sm text-danger">{error}</p> : null}
      {notice ? (
        <p role="status" className="flex flex-wrap items-center gap-2 text-sm text-success">
          <span>{notice}</span>
          {undoMove ? (
            <button type="button" className="action" disabled={busy} onClick={undoLastMove}>
              Undo move
            </button>
          ) : null}
        </p>
      ) : null}
      {loading ? <p role="status" className="text-sm text-muted">Loading calendar…</p> : null}

      {mode === "month" ? (
        <>
          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold text-muted sm:gap-2 sm:text-xs" aria-hidden="true">
            {WEEKDAYS.map((day) => (
              <span key={day}><span className="sm:hidden">{day[0]}</span><span className="hidden sm:inline">{day}</span></span>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-1 sm:gap-2">
            {dates.map((date) => dayCell(date, false))}
          </div>
        </>
      ) : (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-7">
          {dates.map((date) => dayCell(date, true))}
        </div>
      )}

      {!loading && feed && !feed.items.length ? (
        <p className="text-sm text-muted">No scheduled posts in this {mode}. Schedule one below or in the Studio.</p>
      ) : null}

      {selected ? (
        <article className="space-y-3 rounded-xl border border-stroke bg-surface p-4" aria-label={`Post ${selected.id} details`}>
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="font-semibold">Post #{selected.id} · {selected.post_status}</h3>
              <p className="text-sm text-muted">
                {selected.agent_name} · {selected.page_name} ·{" "}
                {formatWhen(selected.published_time || selected.scheduled_time, zone)} ({zone})
              </p>
            </div>
            <button type="button" className="action" onClick={() => setSelectedId(null)}>Close</button>
          </div>
          <p className="line-clamp-3 whitespace-pre-wrap break-words text-sm">{selected.content}</p>
          {selected.hints.length ? (
            <ul className="list-disc space-y-1 pl-5 text-sm text-warning">
              {selected.hints.map((hint) => <li key={hint}>{hint}</li>)}
            </ul>
          ) : null}
          {selected.movable ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="min-w-56 flex-1 text-sm">
                Move to exact time ({zone})
                <input type="datetime-local" className="field mt-1" value={exactTime}
                  onChange={(event) => setExactTime(event.target.value)} />
              </label>
              <button type="button" className="action action-primary" disabled={!exactTime || busy}
                onClick={() => {
                  try {
                    void reschedule(selected, localInputToUtc(exactTime, zone));
                  } catch (cause) {
                    setError(cause instanceof Error ? cause.message : "Choose a valid date and time.");
                  }
                }}>
                Reschedule
              </button>
            </div>
          ) : (
            <p className="text-sm text-muted">This post can no longer be moved.</p>
          )}
          {selected.instagram_status === "failed" ? (
            <div className="flex flex-wrap items-center gap-2">
              <span className="status-pill border-amber-400/50 bg-amber-400/10 text-warning">Instagram failed</span>
              <InstagramRetryButton
                postId={selected.id}
                onResult={(message, ok) => {
                  if (ok) { setNotice(message); setError(""); } else { setError(message); }
                  void refresh();
                }}
              />
              <span className="text-xs text-muted">Facebook is live; only Instagram is retried.</span>
            </div>
          ) : null}
        </article>
      ) : null}
    </section>
  );
}
