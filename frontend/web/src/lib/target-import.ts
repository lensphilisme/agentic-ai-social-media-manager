/**
 * Wave 30: engagement target import parsing (pure, shared by preview UI).
 *
 * Accepts what people actually paste: one URL per line, or CSV/TSV/
 * semicolon rows in either order ("url,label" or "label,url", as
 * exported from spreadsheets/CRMs). A header row naming url/label
 * columns is recognised and skipped. Duplicates (scheme/host case and
 * trailing slash ignored, matching the backend dedupe) and invalid
 * lines are reported, never silently dropped or double-queued.
 */
export type ImportedTarget = { url: string; label: string | null };
export type TargetImport = {
  targets: ImportedTarget[];
  duplicates: string[];
  invalid: { line: number; text: string; reason: string }[];
};

export function normalizeTargetUrl(raw: string): string {
  try {
    const u = new URL(raw.trim());
    const path = u.pathname.replace(/\/+$/, "") || "/";
    return `${u.protocol.toLowerCase()}//${u.host.toLowerCase()}${path}${u.search}`;
  } catch {
    return raw.trim().toLowerCase();
  }
}

function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value);
    return (u.protocol === "http:" || u.protocol === "https:") && u.hostname.includes(".");
  } catch {
    return false;
  }
}

/** Split one CSV-ish line, honouring double-quoted fields. */
function splitRow(line: string): string[] {
  const sep = line.includes("\t") ? "\t" : line.includes(";") && !line.includes(",") ? ";" : ",";
  const cells: string[] = [];
  let cur = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (quoted) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cur += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === sep) { cells.push(cur.trim()); cur = ""; }
    else cur += ch;
  }
  cells.push(cur.trim());
  return cells;
}

export function parseTargetImport(raw: string): TargetImport {
  const targets: ImportedTarget[] = [];
  const duplicates: string[] = [];
  const invalid: TargetImport["invalid"] = [];
  const seen = new Set<string>();
  const lines = (raw || "").split(/\r?\n/);
  lines.forEach((line, index) => {
    const text = line.trim();
    if (!text) return;
    const cells = splitRow(text).filter(Boolean);
    const lower = cells.map((c) => c.toLowerCase());
    // Header row from a spreadsheet export.
    if (lower.some((c) => ["url", "link", "target_url", "target"].includes(c))
        && lower.some((c) => ["label", "name", "target_label", "creator"].includes(c))) {
      return;
    }
    const urlCell = cells.find(isHttpUrl);
    if (!urlCell) {
      invalid.push({
        line: index + 1,
        text: text.slice(0, 120),
        reason: /^https?:/i.test(text)
          ? "not a valid public http(s) URL"
          : "no http(s) URL found on this line",
      });
      return;
    }
    const label = cells.find((c) => c !== urlCell) || null;
    const key = normalizeTargetUrl(urlCell);
    if (seen.has(key)) {
      duplicates.push(urlCell);
      return;
    }
    seen.add(key);
    targets.push({ url: urlCell, label: label ? label.slice(0, 255) : null });
  });
  return { targets, duplicates, invalid };
}
