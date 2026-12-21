import { localInputToUtc } from "./display-time";

/** Date-only (YYYY-MM-DD) helpers for the content calendar. All arithmetic
 * is on calendar dates in the account timezone; instants are only produced
 * through localInputToUtc, which is DST-correct and rejects nonexistent or
 * ambiguous wall-clock times. */

export function todayInZone(zone: string): string {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
    }).format(new Date());
  } catch {
    return new Date().toISOString().slice(0, 10);
  }
}

function toUtcDate(date: string): Date {
  return new Date(`${date}T12:00:00Z`);
}

export function addDays(date: string, days: number): string {
  const next = toUtcDate(date);
  next.setUTCDate(next.getUTCDate() + days);
  return next.toISOString().slice(0, 10);
}

export function addMonths(date: string, months: number): string {
  const [year, month, day] = date.split("-").map(Number);
  const target = new Date(Date.UTC(year, month - 1 + months, 1, 12));
  const lastDay = new Date(Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0)).getUTCDate();
  target.setUTCDate(Math.min(day, lastDay));
  return target.toISOString().slice(0, 10);
}

/** Sunday-start week containing `date`. */
export function weekDates(date: string): string[] {
  const start = addDays(date, -toUtcDate(date).getUTCDay());
  return Array.from({ length: 7 }, (_, i) => addDays(start, i));
}

/** Six Sunday-start weeks covering the month containing `date`. */
export function monthDates(date: string): string[] {
  const first = `${date.slice(0, 8)}01`;
  const start = addDays(first, -toUtcDate(first).getUTCDay());
  return Array.from({ length: 42 }, (_, i) => addDays(start, i));
}

export function dateLabel(date: string, style: "day" | "month" | "full" = "day", locale?: string): string {
  const options: Intl.DateTimeFormatOptions =
    style === "month" ? { month: "long", year: "numeric" }
    : style === "full" ? { weekday: "long", month: "long", day: "numeric" }
    : { weekday: "short", month: "short", day: "numeric" };
  return new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" }).format(toUtcDate(date));
}

export function dayNumber(date: string): number {
  return Number(date.slice(8, 10));
}

function startOfDayUtc(date: string, zone: string): string {
  // A few zones skip midnight on DST days; step forward until a wall-clock
  // time exists so the range bound never throws.
  for (const hour of ["00:00", "01:00", "02:00", "03:00"]) {
    try {
      return localInputToUtc(`${date}T${hour}`, zone);
    } catch { /* try the next hour */ }
  }
  return `${date}T00:00:00.000Z`;
}

/** UTC range covering the given account-timezone calendar dates. */
export function rangeForDates(dates: string[], zone: string) {
  return {
    from_iso: startOfDayUtc(dates[0], zone),
    to_iso: startOfDayUtc(addDays(dates[dates.length - 1], 1), zone),
  };
}
