/**
 * Wave 29 studio/templates speed helpers — pure, node-testable.
 * Search is accent-insensitive multi-term AND (every term must hit
 * somewhere), so "cafe quote" / "what if moon" narrow instead of
 * returning the whole catalog.
 */

export function normalizeSearchText(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[-_/]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function searchTerms(query: string): string[] {
  const normalized = normalizeSearchText(query);
  return normalized ? normalized.split(" ") : [];
}

export function matchesSearch(query: string, fields: readonly (string | null | undefined)[]): boolean {
  const terms = searchTerms(query);
  if (!terms.length) return true;
  const haystack = normalizeSearchText(fields.filter(Boolean).join(" "));
  return terms.every((term) => haystack.includes(term));
}

export type TemplateFilter = "all" | "favourites" | "recent" | "selected" | "auto" | "needs-upload";

export type FilterableTemplate = {
  id: string;
  name: string;
  description?: string;
  autonomous?: boolean;
};

export function templateMatchesFilter(
  template: FilterableTemplate,
  filter: TemplateFilter,
  sets: { favourites: ReadonlySet<string>; recent: ReadonlySet<string>; selected: ReadonlySet<string> },
): boolean {
  switch (filter) {
    case "favourites": return sets.favourites.has(template.id);
    case "recent": return sets.recent.has(template.id);
    case "selected": return sets.selected.has(template.id);
    case "auto": return template.autonomous === true;
    case "needs-upload": return template.autonomous === false;
    default: return true;
  }
}

/** Filter families, dropping empty ones; family label is searchable too. */
export function filterTemplateFamilies<F extends { id: string; label: string; templates: readonly FilterableTemplate[] }>(
  families: readonly F[],
  query: string,
  filter: TemplateFilter,
  sets: { favourites: ReadonlySet<string>; recent: ReadonlySet<string>; selected: ReadonlySet<string> },
): { family: F; templates: F["templates"][number][] }[] {
  const out: { family: F; templates: F["templates"][number][] }[] = [];
  for (const family of families) {
    const templates = family.templates.filter(
      (t) =>
        templateMatchesFilter(t, filter, sets) &&
        matchesSearch(query, [t.name, t.id, t.description, family.label]),
    );
    if (templates.length) out.push({ family, templates });
  }
  return out;
}

export type PoolSort = "newest" | "oldest" | "name" | "used" | "size";
export type SortablePoolItem = {
  id: number;
  label: string;
  filename: string;
  size_bytes: number;
  use_count: number;
};

export function filterSortPoolItems<T extends SortablePoolItem>(
  items: readonly T[],
  query: string,
  sort: PoolSort,
): T[] {
  const shown = items.filter((item) => matchesSearch(query, [item.label, item.filename]));
  const byName = (a: T, b: T) =>
    (a.label || a.filename).localeCompare(b.label || b.filename, undefined, { sensitivity: "base" });
  switch (sort) {
    case "oldest": return [...shown].sort((a, b) => a.id - b.id);
    case "name": return [...shown].sort(byName);
    case "used": return [...shown].sort((a, b) => b.use_count - a.use_count || byName(a, b));
    case "size": return [...shown].sort((a, b) => b.size_bytes - a.size_bytes || byName(a, b));
    default: return [...shown].sort((a, b) => b.id - a.id);
  }
}

export type SeriesFilter = "all" | "planned" | "in_progress" | "completed" | "canceled";

export function filterSeries<T extends { title: string; brief: string; status: string }>(
  rows: readonly T[],
  query: string,
  filter: SeriesFilter,
): T[] {
  return rows.filter(
    (row) =>
      (filter === "all" || row.status === filter ||
        // "scheduled" series are actively publishing too.
        (filter === "in_progress" && row.status === "scheduled")) &&
      matchesSearch(query, [row.title, row.brief, row.status]),
  );
}

/** Move one part; returns a new array, clamped, never mutates input. */
export function movePart<T>(parts: readonly T[], index: number, delta: -1 | 1): T[] {
  const next = [...parts];
  const target = index + delta;
  if (index < 0 || index >= next.length || target < 0 || target >= next.length) return next;
  [next[index], next[target]] = [next[target], next[index]];
  return next;
}

/** Tiny LRU for caption-preview blob URLs: toggling a style back is instant. */
export class PreviewCache {
  private map = new Map<string, string>();
  private capacity: number;
  constructor(capacity = 12) { this.capacity = capacity; }
  get(key: string): string | undefined {
    const value = this.map.get(key);
    if (value !== undefined) {
      this.map.delete(key);
      this.map.set(key, value);
    }
    return value;
  }
  /** Returns evicted URLs the caller should revoke. */
  set(key: string, url: string): string[] {
    const evicted: string[] = [];
    const existing = this.map.get(key);
    if (existing && existing !== url) evicted.push(existing);
    this.map.delete(key);
    this.map.set(key, url);
    while (this.map.size > this.capacity) {
      const oldest = this.map.keys().next().value as string;
      evicted.push(this.map.get(oldest) as string);
      this.map.delete(oldest);
    }
    return evicted;
  }
  clear(): string[] {
    const urls = [...this.map.values()];
    this.map.clear();
    return urls;
  }
  get size(): number { return this.map.size; }
}
