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

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/**
 * Month/week content calendar (WAVE 3C). Dates and times are the account
 * timezone's wall clock (server-computed local_date/local_time). Desktop:
 * drag a post onto another day. Touch/keyboard: tap a post to arm it, then
 * tap the target day, or pick an exact time in the panel below. Moving keeps
 * the time of day; past times are rejected by the shared policy on both the
 * client (assertFutureSchedule) and the server (PATCH /posts/{id}).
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
  const mutation = useRef(false);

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

  const reschedule = useCallback(async (item: CalendarItem, iso: string) => {
    if (mutation.current) return;
    mutation.current = true;
    setBusy(true);
    setError("");
    try {
      assertFutureSchedule(iso);
      await apiPatchJson("/posts/" + item.id, {
        scheduled_time: iso, post_status: "scheduled", approved: item.approved,
        expected_revision: item.revision,
      });
      setNotice(`Post #${item.id} moved to ${formatWhen(iso, zone)} (${zone}).${item.approved ? "" : " It is still awaiting approval."}`);
      setSelectedId(null);
      await refresh();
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
      void reschedule(item, iso);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "That day and time is not valid.");
    }
  }

  function arm(item: CalendarItem) {
    if (selectedId === item.id) {
      setSelectedId(null);
      return;
    }
    setSelectedId(item.id);
    setExactTime(item.scheduled_time ? utcToLocalInput(item.scheduled_time, zone) : "");
    setNotice(item.movable
      ? `Post #${item.id} selected — tap another day to move it, drag it, or pick an exact time below.`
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
      draggable={item.movable && !busy}
      onDragStart={(event) => {
        setDragId(item.id);
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", String(item.id));
      }}
      onDragEnd={() => { setDragId(null); setDropDate(null); }}
      onClick={(event) => { event.stopPropagation(); arm(item); }}
      aria-pressed={selectedId === item.id}
      aria-label={`Post ${item.id}, ${item.post_status}, ${item.local_time} on ${dateLabel(item.local_date, "full")}${item.conflicts_with.length ? ", has a scheduling conflict" : ""}`}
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
        } ${inMonth ? "" : "opacity-45"} ${selected?.movable ? "cursor-pointer" : ""}`}
      >
        <div className={`mb-1 flex items-baseline justify-between gap-1 text-xs ${date === today ? "font-bold" : "text-muted"}`}>
          <span>{tall ? dateLabel(date) : dayNumber(date)}</span>
          {items.length ? <span aria-label={`${items.length} posts`}>{items.length}</span> : null}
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
            Times in {zone}. Drag a post to another day, or tap it and then tap the target day.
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
          <h3 className="text-base font-semibold">{heading}</h3>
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
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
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
