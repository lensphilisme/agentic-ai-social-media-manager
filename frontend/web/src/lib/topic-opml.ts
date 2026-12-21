/**
 * Wave 71: OPML export builder, split from topic-ux.ts and loaded
 * on the Export click only — it no longer rides in the /topics
 * sync chunk for a rarely-used download.
 */

function xmlEscape(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;")
    .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

/** OPML 2.0 export of RSS sources (round-trips through import). */
export function buildOpml(
  sources: { kind: string; config: Record<string, unknown> }[],
  title = "Agentic AI feeds",
): string {
  const outlines = sources
    .filter((s) => s.kind === "rss")
    .map((s) => String(s.config?.url || "").trim())
    .filter(Boolean)
    .map((url) => {
      let host = url;
      try { host = new URL(url).hostname; } catch { /* keep raw */ }
      return `    <outline type="rss" text="${xmlEscape(host)}" title="${xmlEscape(host)}" xmlUrl="${xmlEscape(url)}"/>`;
    });
  return [
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<opml version="2.0">`,
    `  <head><title>${xmlEscape(title)}</title></head>`,
    `  <body>`,
    ...outlines,
    `  </body>`,
    `</opml>`,
    ``,
  ].join("\n");
}

