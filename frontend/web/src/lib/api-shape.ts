/**
 * Wave 66: malformed-API-shape guards.
 *
 * Every panel used to trust the JSON shape end to end (`data.templates
 * .map(...)`, `item.duration_seconds.toFixed(1)`, a name that is an
 * object rendered as a React child). One partial/drifted record — an
 * older backend, a half-written row, a proxy error page parsed as
 * JSON — white-screened the whole panel.
 *
 * Contract for callers: sanitise at the fetch boundary. Keep every
 * record that can be shown honestly, drop the ones that cannot, and
 * tell the user how many were dropped with a retry — never invent
 * numbers, never crash for one bad record.
 *
 * Coercion is deliberately narrow: numeric strings count as numbers
 * (form-encoded drift), everything else of the wrong type falls back
 * or drops the record. Strings are capped so a huge field cannot
 * blow up layout/memory; caps are far above real values.
 */

export type Rec = Record<string, unknown>;

export const isRec = (v: unknown): v is Rec =>
  typeof v === "object" && v !== null && !Array.isArray(v);

/** The array, or [] for anything else (null, object, string, number). */
export const asArr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

/** A capped string; non-strings become the fallback. */
export function str(v: unknown, fallback = "", max = 500): string {
  return typeof v === "string" ? v.slice(0, max) : fallback;
}

/** A finite number (numeric strings accepted); else the fallback. */
export function num(v: unknown, fallback = 0): number {
  const n = typeof v === "number" ? v
    : typeof v === "string" && v.trim() ? Number(v) : NaN;
  return Number.isFinite(n) ? n : fallback;
}

/** A finite number or null — for "not measured yet" fields. */
export function numOrNull(v: unknown): number | null {
  const n = num(v, NaN);
  return Number.isFinite(n) ? n : null;
}

export const bool = (v: unknown, fallback = false): boolean =>
  typeof v === "boolean" ? v : fallback;

/** A positive integer id (numeric strings accepted), else null. */
export function idNum(v: unknown): number | null {
  const n = num(v, NaN);
  return Number.isInteger(n) && n > 0 ? n : null;
}

/**
 * Map raw rows through a sanitiser that returns null for a record
 * that cannot be shown, drop duplicate keys (first wins — a repeated
 * id would break React keys and selection sets), and report how
 * many records were dropped so the panel can say so honestly.
 */
export function cleanRows<T>(
  raw: unknown,
  clean: (row: Rec) => T | null,
  key: (row: T, index: number) => string | number,
): { rows: T[]; dropped: number } {
  const rows: T[] = [];
  const seen = new Set<string | number>();
  let dropped = 0;
  let index = 0;
  for (const item of asArr(raw)) {
    const row = isRec(item) ? clean(item) : null;
    const rowKey = row === null ? null : key(row, index);
    index += 1;
    if (row === null || rowKey === null || seen.has(rowKey)) { dropped += 1; continue; }
    seen.add(rowKey);
    rows.push(row);
  }
  // A non-array payload is one malformed answer, not zero records:
  // count it so the panel shows its error/notice instead of a
  // misleading empty state.
  if (!Array.isArray(raw) && raw !== null && raw !== undefined) dropped += 1;
  return { rows, dropped };
}

/** Plain-language dropped-records notice shared by the panels. */
export function droppedNote(dropped: number, what: string): string {
  return `${dropped} ${what}${dropped === 1 ? "" : "s"} could not be shown because ` +
    `${dropped === 1 ? "its" : "their"} data was incomplete. The rest are shown below — try again in a moment.`;
}
