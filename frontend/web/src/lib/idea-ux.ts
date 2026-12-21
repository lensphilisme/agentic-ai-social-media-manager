/**
 * Wave 96: idea/inspiration helpers split out of topic-ux.ts so the
 * /topics sync chunk stops carrying paste-import parsing it never
 * calls (whole-module inclusion; topics headroom was the tightest).
 * Pure functions, same contracts as Wave 33.
 */

export interface IdeaImportItem {
  title: string;
  body: string;
  source_type: "text" | "link";
  source_url: string | null;
  tags: string[];
}

const URL_RE = /https?:\/\/[^\s<>"')\]]+/i;

/** Pull #hashtags out of text; returns cleaned text + unique tags. */
export function extractTags(text: string): { text: string; tags: string[] } {
  const tags: string[] = [];
  const cleaned = text.replace(/(^|\s)#([\p{L}\p{N}_-]{1,40})/gu, (_m, lead, tag) => {
    const clean = String(tag).toLowerCase();
    if (!tags.includes(clean)) tags.push(clean);
    return lead;
  }).replace(/\s{2,}/g, " ").trim();
  return { text: cleaned, tags };
}

/**
 * Paste-many idea import, one idea per line. Accepted shapes:
 *   Plain title #tag
 *   Title | https://example.com/post | #tag #tag
 *   https://example.com/post            (link idea, title from host/path)
 *   [Title](https://example.com/post)  (markdown link)
 * Duplicates (same title or same link, case-insensitive) are dropped
 * and counted so the preview can say so before anything is saved.
 */
export function parseIdeaImport(text: string): {
  items: IdeaImportItem[]; duplicates: number; blank: number;
} {
  const items: IdeaImportItem[] = [];
  const seen = new Set<string>();
  let duplicates = 0;
  let blank = 0;
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.replace(/^[-*•\d.)\s]+/, "").trim();
    if (!line) { blank += 1; continue; }
    let title = line;
    let url: string | null = null;
    let extraTags: string[] = [];
    const markdown = line.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)\s*(.*)$/);
    if (markdown) {
      title = markdown[1].trim();
      url = markdown[2].trim();
      extraTags = extractTags(markdown[3] || "").tags;
    } else if (line.includes("|")) {
      const parts = line.split("|").map((part) => part.trim()).filter(Boolean);
      title = parts[0] || "";
      for (const part of parts.slice(1)) {
        const found = part.match(URL_RE);
        if (found && !url) url = found[0];
        else extraTags.push(...extractTags(part).tags);
      }
    } else {
      const found = line.match(URL_RE);
      if (found) {
        url = found[0];
        title = line.replace(found[0], "").replace(/[-–—:]\s*$/, "").trim();
      }
    }
    const extracted = extractTags(title);
    title = extracted.text;
    const tags = [...new Set([...extracted.tags, ...extraTags])].slice(0, 20);
    if (!title && url) {
      try {
        const parsed = new URL(url);
        title = `${parsed.hostname}${parsed.pathname === "/" ? "" : parsed.pathname}`.slice(0, 120);
      } catch { title = url.slice(0, 120); }
    }
    if (!title) { blank += 1; continue; }
    const key = (url || title).toLowerCase();
    if (seen.has(key)) { duplicates += 1; continue; }
    seen.add(key);
    items.push({
      title: title.slice(0, 300), body: "",
      source_type: url ? "link" : "text", source_url: url, tags,
    });
  }
  return { items, duplicates, blank };
}

export type InspirationSort = "bank" | "views" | "likes" | "title";

/** Page-local sort (the bank API pages server-side; label it as such). */
export function sortInspiration<T extends {
  title: string; view_count: number | null; like_count: number | null;
}>(items: T[], sort: InspirationSort): T[] {
  if (sort === "bank") return items;
  const copy = [...items];
  if (sort === "title") {
    copy.sort((a, b) => a.title.localeCompare(b.title));
  } else {
    const field = sort === "views" ? "view_count" : "like_count";
    copy.sort((a, b) => (b[field] ?? -1) - (a[field] ?? -1));
  }
  return copy;
}

/** First URL in pasted text, for quick-capture link detection. */
export function firstUrl(text: string): string | null {
  const found = text.match(URL_RE);
  return found ? found[0] : null;
}
