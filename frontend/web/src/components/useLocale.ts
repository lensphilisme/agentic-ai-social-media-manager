"use client";

/**
 * Wave 47: current UI language as an external store (localStorage +
 * change event), same pattern as ThemeToggle — every mounted chrome
 * surface stays in sync, other tabs included via the storage event.
 * Server render is English; the stored choice applies on hydration.
 *
 * Wave 62: ES/HT dictionaries are lazy chunks. The snapshot carries
 * "locale:loaded" so the pack's arrival (LOCALE_EVENT from
 * loadLocale) re-renders chrome even though the language itself did
 * not change; until then t() falls back to English. Mounting also
 * kicks loadLocale, covering a language picked in another tab whose
 * pack this tab has not fetched yet.
 */
import { useEffect, useSyncExternalStore } from "react";
import {
  LOCALE_EVENT,
  getLocaleSnapshot,
  loadLocale,
  setStoredLocale,
  type Locale,
} from "@/lib/i18n";

function subscribe(onChange: () => void) {
  window.addEventListener(LOCALE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(LOCALE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function useLocale(): [Locale, (next: Locale) => void] {
  const snapshot = useSyncExternalStore(subscribe, getLocaleSnapshot, () => "en:1");
  const locale = snapshot.split(":")[0] as Locale;
  // Keep <html lang> truthful for screen readers when the choice
  // arrives from another tab (same-tab clicks already set it), and
  // make sure this tab actually fetches that language's pack.
  useEffect(() => {
    document.documentElement.lang = locale;
    void loadLocale(locale);
    // Pack present and this render committed in the chosen
    // language: release the root layout's pre-paint hold.
    if (snapshot.endsWith(":1")) {
      delete document.documentElement.dataset.localePending;
    }
  }, [locale, snapshot]);
  return [locale, setStoredLocale];
}
