/**
 * Wave 33 pure helpers for Topics / RSS speed: feed-health states
 * and OPML parse. Idea/inspiration helpers moved to lib/idea-ux.ts
 * in Wave 96 (topics sync bytes). No fetching here — every function
 * is unit-assertable in node.
 */

export type FeedState =
  | "healthy" | "failing" | "disabled" | "never_fetched" | "stale"
  | "seed" | "clock_skew";

export interface FeedLike {
  enabled: boolean;
  /** "rss" feeds are fetched; anything else (seed) is a manual list.
   *  Absent means rss — the sources cleaner defaults kind to "rss". */
  kind?: string;
  last_success_at?: string | null;
  last_error?: string | null;
  consecutive_failures?: number;
}

export const FEED_STATE_LABELS: Record<FeedState, string> = {
  healthy: "Healthy",
  failing: "Failing",
  disabled: "Disabled",
  never_fetched: "Never fetched",
  stale: "Stale (7d+)",
  seed: "Seed list",
  clock_skew: "Clock skew",
};

/** Wave 96: feed-health labels in the UI languages. These strings
 *  live here, not in the chrome/deep i18n packs: the Topics tab body
 *  is not deep-translated yet, and topic-ux is already in the topics
 *  chunk, so ES/HT badges cost no other route anything. Chrome-grade
 *  wording, same not-native-reviewed caveat as lib/i18n. */
export type FeedLabelLocale = "en" | "es" | "ht";

// Arrays in FEED_STATE_LABELS key order (healthy..clock_skew) —
// repeating the seven keys per locale would cost topics sync bytes.
const FEED_STATE_ORDER = Object.keys(FEED_STATE_LABELS) as FeedState[];
const FEED_LABELS_ES = [
  "Saludable", "Con fallos", "Desactivado", "Nunca obtenido",
  "Obsoleto (7d+)", "Lista semilla", "Desfase de reloj",
];
const FEED_LABELS_HT = [
  "An sante", "Ap echwe", "Dezaktive", "Pa janm chèche",
  "Vye (7 jou+)", "Lis grenn", "Revèy la pa bon",
];

export function feedStateLabel(
  state: FeedState,
  locale: FeedLabelLocale = "en",
): string {
  if (locale === "en") return FEED_STATE_LABELS[state];
  const labels = locale === "es" ? FEED_LABELS_ES : FEED_LABELS_HT;
  return labels[FEED_STATE_ORDER.indexOf(state)] ?? FEED_STATE_LABELS[state];
}

/** One-line explanation for the two states a badge alone can't carry. */
export function feedStateHint(
  state: FeedState,
  locale: FeedLabelLocale = "en",
): string | null {
  if (state === "seed") {
    if (locale === "es") return "Lista manual: no se obtiene.";
    if (locale === "ht") return "Lis alamen: yo pa chèche l.";
    return "Manual list — not fetched.";
  }
  if (state === "clock_skew") {
    if (locale === "es") return "Última obtención en el futuro: revisa el reloj.";
    if (locale === "ht") return "Dènye rechèch la nan lavni: tcheke revèy la.";
    return "Last fetch is in the future — check the server clock.";
  }
  return null;
}

/**
 * Mirror of the backend health state (api/routes/topics.py
 * _source_state, Wave 95) so chips/filter/summary agree with the API:
 * disabled first, then seed (enabled non-rss is a manual list, never
 * "never fetched"), then failing, never_fetched, clock_skew
 * (last_success_at more than 15min in the future is bad data, not
 * health), stale at 7d+, else healthy.
 */
export function feedState(source: FeedLike, now: Date = new Date()): FeedState {
  if (!source.enabled) return "disabled";
  if (source.kind && source.kind !== "rss") return "seed";
  if ((source.consecutive_failures ?? 0) > 0 || source.last_error) return "failing";
  if (!source.last_success_at) return "never_fetched";
  const last = new Date(source.last_success_at).getTime();
  if (Number.isNaN(last)) return "never_fetched";
  if (last > now.getTime() + 15 * 60 * 1000) return "clock_skew";
  return now.getTime() - last >= 7 * 24 * 3600 * 1000 ? "stale" : "healthy";
}

export function feedHealthSummary(
  sources: FeedLike[],
  now: Date = new Date(),
): Record<FeedState | "total", number> {
  const summary: Record<FeedState | "total", number> = {
    total: sources.length, healthy: 0, failing: 0, disabled: 0,
    never_fetched: 0, stale: 0, seed: 0, clock_skew: 0,
  };
  for (const source of sources) summary[feedState(source, now)] += 1;
  return summary;
}

/** "3h ago" / "12d ago" — compact age for last-fetched lines. */
export function relativeAge(iso: string | null | undefined, now: Date = new Date()): string {
  if (!iso) return "never";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "never";
  // Wave 98: >15min future is clock_skew (feedState), not "just now".
  if (then - now.getTime() > 15 * 60 * 1000) return "in the future";
  const minutes = Math.max(0, Math.floor((now.getTime() - then) / 60000));
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 48) return `${hours}h ago`;
  return `${Math.floor(hours / 24)}d ago`;
}

/** Feed URLs inside OPML text (preview count before importing). */
export function parseOpmlUrls(text: string): string[] {
  const urls: string[] = [];
  const seen = new Set<string>();
  for (const match of text.matchAll(/xmlUrl\s*=\s*"([^"]+)"|xmlUrl\s*=\s*'([^']+)'/gi)) {
    const url = (match[1] || match[2] || "").trim()
      .replace(/&amp;/g, "&").replace(/&quot;/g, '"');
    if (url && !seen.has(url.toLowerCase())) {
      seen.add(url.toLowerCase());
      urls.push(url);
    }
  }
  return urls;
}

export function looksLikeOpml(text: string): boolean {
  return /<\s*opml[\s>]/i.test(text) || /xmlUrl\s*=/i.test(text);
}
