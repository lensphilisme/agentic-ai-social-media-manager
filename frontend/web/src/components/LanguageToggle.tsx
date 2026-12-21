"use client";

/**
 * Wave 47: EN / ES / HT segmented toggle for the app language.
 * Compact form rides in the panel header next to ThemeToggle; the
 * full form (Account) adds the plain-language note that this changes
 * menus/buttons only, never the language posts are written in.
 */
import { LOCALES, LOCALE_NAMES, LOCALE_SHORT, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

export function LanguageToggle({ compact = false }: { compact?: boolean }) {
  const [locale, setLocale] = useLocale();
  const group = (
    <div
      role="group"
      aria-label={t(locale, "uiLanguage")}
      className={`items-center gap-0.5 rounded-xl border border-stroke bg-surface p-0.5 ${compact ? "hidden md:inline-flex" : "inline-flex"}`}
    >
      {LOCALES.map((option) => {
        const active = option === locale;
        return (
          <button
            key={option}
            type="button"
            aria-pressed={active}
            aria-label={LOCALE_NAMES[option]}
            lang={option}
            title={LOCALE_NAMES[option]}
            onClick={() => setLocale(option)}
            className={`min-h-11 min-w-11 rounded-lg px-2 text-xs font-semibold ${
              active
                ? "bg-[color-mix(in_srgb,var(--success)_16%,transparent)] text-foreground shadow-[inset_0_0_0_1px_var(--accent-2)]"
                : "text-muted hover:bg-surface-2 hover:text-foreground"
            }`}
          >
            {compact ? LOCALE_SHORT[option] : LOCALE_NAMES[option]}
          </button>
        );
      })}
    </div>
  );
  if (compact) {
    // Wave 73: three 44px segments (136px) cannot share a 360px bar
    // with brand/search/bell/theme. A native select keeps every
    // language one tap away at 68px (codes, like the segments).
    return (
      <>
        <select
          aria-label={`${t(locale, "uiLanguage")}: ${LOCALE_NAMES[locale]}`}
          value={locale}
          onChange={(e) => setLocale(e.target.value as (typeof LOCALES)[number])}
          className="min-h-11 w-[4.25rem] shrink-0 rounded-xl border border-stroke bg-surface px-2 text-xs font-semibold text-foreground md:hidden"
        >
          {LOCALES.map((option) => (
            <option key={option} value={option} lang={option}>
              {LOCALE_SHORT[option]}
            </option>
          ))}
        </select>
        {group}
      </>
    );
  }
  return (
    <div>
      <p className="text-sm font-medium">{t(locale, "uiLanguage")}</p>
      <p className="mt-0.5 mb-2 max-w-md text-sm text-muted">{t(locale, "uiLanguageHelp")}</p>
      {group}
    </div>
  );
}
