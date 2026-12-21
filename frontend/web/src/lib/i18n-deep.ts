/**
 * Wave 80: deep page-body i18n (studio Manual/AI flows, comments,
 * calendar, agents list/editor, notifications centre).
 *
 * Why not the chrome dictionary in lib/i18n.ts? That English dict
 * rides every panel route's synchronous chunk, and agents/new sits
 * exactly on the 4kB-headroom line — ~200 deep-body strings there
 * would breach perf budgets on routes that never show them. So
 * deep strings keep their English text inline at the call site
 * (sync, zero dict growth, readable in review) and only the ES/HT
 * translations live in the lazy packs (lib/i18n-es.ts / i18n-ht.ts,
 * `deep` field). Until a pack arrives — or if a key is ever missing
 * — the English call-site text renders: never a raw key.
 *
 * Key/placeholder parity between call sites and both packs is
 * enforced by test_wave47_i18n (wave-80 deep tests). ES/HT here is
 * chrome-grade, not native-speaker reviewed.
 */
import { bundles, type Locale } from "./i18n";

/** Translate a deep-body string; `{name}` placeholders fill from
 *  vars, same contract as t() in lib/i18n.ts. */
export function td(
  locale: Locale,
  key: string,
  en: string,
  vars?: Record<string, string>,
): string {
  let text = bundles[locale]?.deep[key] ?? en;
  for (const name in vars) text = text.replaceAll(`{${name}}`, vars[name]);
  return text;
}
