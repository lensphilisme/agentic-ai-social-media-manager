// Wave 15 — pure form/table helpers (no React): inline validation,
// paste/import parsing, date quick-picks, sort/filter/paginate, column prefs.

export type Validator = (value: string) => string | null;

export const required =
  (label = "This field"): Validator =>
  (v) => (v.trim() ? null : `${label} is required.`);
export const maxLen =
  (n: number, label = "This field"): Validator =>
  (v) => (v.length <= n ? null : `${label} is ${v.length - n} characters over the ${n} limit.`);
export const urlLike: Validator = (v) => {
  const s = v.trim();
  if (!s) return null;
  try {
    const u = new URL(/^https?:\/\//i.test(s) ? s : `https://${s}`);
    return u.hostname.includes(".") ? null : "That address needs a domain like example.com.";
  } catch {
    return "That does not look like a web address.";
  }
};
// Wave 90: minLen/emailLike/runValidators removed — no callers anywhere
// in src/scripts, and this module ships whole in several routes' sync JS.

/** Split pasted text (lines / commas / semicolons / tabs / CSV quotes) into
 *  clean unique items. Strips surrounding quotes and a leading bullet/#. */
export function parsePasteList(text: string, opts: { keepHash?: boolean } = {}): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const raw of text.split(/[\n\r,;\t]+/)) {
    let item = raw.trim().replace(/^[-*•]\s+/, "").replace(/^"(.*)"$/, "$1").trim();
    if (!opts.keepHash) item = item.replace(/^#/, "");
    if (!item) continue;
    const key = item.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(item);
  }
  return out;
}

/** Lines that fail validation, with 1-based line numbers — for inline
 *  per-line errors instead of one opaque submit failure. */
export function invalidLines(
  text: string,
  validate: Validator,
): { line: number; value: string; error: string }[] {
  const out: { line: number; value: string; error: string }[] = [];
  text.split("\n").forEach((raw, i) => {
    const value = raw.trim();
    if (!value) return;
    const error = validate(value);
    if (error) out.push({ line: i + 1, value, error });
  });
  return out;
}

// ---- date/time quick picks -------------------------------------------------
const pad = (n: number) => String(n).padStart(2, "0");
export const toDateValue = (d: Date) =>
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
export const toDateTimeLocalValue = (d: Date) =>
  `${toDateValue(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}`;

export type DatePreset = { id: string; label: string; from: string; through: string };
export function dateRangePresets(now = new Date()): DatePreset[] {
  const day = (offset: number) => {
    const d = new Date(now);
    d.setDate(d.getDate() + offset);
    return toDateValue(d);
  };
  return [
    { id: "today", label: "Today", from: day(0), through: day(0) },
    { id: "yesterday", label: "Yesterday", from: day(-1), through: day(-1) },
    { id: "7d", label: "Last 7 days", from: day(-6), through: day(0) },
    { id: "30d", label: "Last 30 days", from: day(-29), through: day(0) },
    { id: "all", label: "All time", from: "", through: "" },
  ];
}
// ---- table sort / filter / paginate ---------------------------------------
export type SortDir = "asc" | "desc";
export function sortRows<T>(
  rows: readonly T[],
  key: (row: T) => string | number | null | undefined,
  dir: SortDir,
): T[] {
  const sign = dir === "asc" ? 1 : -1;
  return [...rows].sort((a, b) => {
    const va = key(a);
    const vb = key(b);
    if (va == null && vb == null) return 0;
    if (va == null) return 1; // blanks last either direction
    if (vb == null) return -1;
    if (typeof va === "number" && typeof vb === "number") return (va - vb) * sign;
    return String(va).localeCompare(String(vb), undefined, { numeric: true, sensitivity: "base" }) * sign;
  });
}
export function filterRows<T>(rows: readonly T[], query: string, haystack: (row: T) => string): T[] {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return [...rows];
  return rows.filter((row) => {
    const text = haystack(row).toLowerCase();
    return terms.every((t) => text.includes(t));
  });
}
export function paginate<T>(rows: readonly T[], page: number, pageSize: number) {
  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(Math.max(1, page), totalPages);
  const start = (safePage - 1) * pageSize;
  return {
    page: safePage,
    totalPages,
    total: rows.length,
    rows: rows.slice(start, start + pageSize),
    from: rows.length ? start + 1 : 0,
    to: Math.min(rows.length, start + pageSize),
  };
}

/** IANA timezone options for SearchableSelect (~400 zones, type to filter). */
export function timeZoneOptions(): { value: string; label: string }[] {
  const zones = typeof Intl.supportedValuesOf === "function"
    ? Intl.supportedValuesOf("timeZone") : ["America/New_York", "UTC"];
  return zones.map((tz) => ({ value: tz, label: tz.replaceAll("_", " ") }));
}

// ---- persisted prefs (column visibility, page size, sort) ------------------
export function readPref<T>(key: string, fallback: T): T {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}
export function writePref(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode — prefs are best-effort */
  }
}
