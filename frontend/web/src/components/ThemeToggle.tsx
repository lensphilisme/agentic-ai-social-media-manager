"use client";

import { useEffect, useSyncExternalStore } from "react";

export type ThemePreference = "light" | "dark" | "system";

const STORAGE_KEY = "theme";
const COOKIE_KEY = "theme";

function resolveTheme(pref: ThemePreference): "light" | "dark" {
  if (pref === "system") {
    return window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  return pref;
}

function applyPreference(pref: ThemePreference) {
  document.documentElement.dataset.theme = resolveTheme(pref);
  document.documentElement.dataset.themePref = pref;
  try {
    window.localStorage.setItem(STORAGE_KEY, pref);
  } catch {
    /* storage unavailable; cookie below still persists */
  }
  document.cookie = `${COOKIE_KEY}=${pref}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
  // Notify every mounted toggle (header + Account) in this tab;
  // the storage event covers other tabs.
  window.dispatchEvent(new Event("theme-pref-change"));
}

function subscribePreference(onChange: () => void) {
  window.addEventListener("theme-pref-change", onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener("theme-pref-change", onChange);
    window.removeEventListener("storage", onChange);
  };
}

function currentPreference(): ThemePreference {
  // localStorage first: it is the newest value when another tab
  // changed the theme (the DOM dataset only reflects page load /
  // this tab's own clicks). DOM is the cookie-backed fallback.
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark" || stored === "system") return stored;
  } catch {
    /* ignore */
  }
  const fromDom = document.documentElement.dataset.themePref;
  if (fromDom === "light" || fromDom === "dark" || fromDom === "system") return fromDom;
  return "dark";
}

const OPTIONS: { value: ThemePreference; label: string; icon: string }[] = [
  // Wave 42: a glyph beside each label so the control reads at a
  // glance in the crowded header row; text stays for clarity.
  { value: "light", label: "Light", icon: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10Zm0-15v2m0 16v2M2 12h2m16 0h2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4m0-14.2-1.4 1.4M6.3 17.7l-1.4 1.4" },
  { value: "dark", label: "Dark", icon: "M20 13.5A8.5 8.5 0 1 1 10.5 4a7 7 0 0 0 9.5 9.5Z" },
  { value: "system", label: "System", icon: "M4 5h16v11H4Zm8 11v3m-4 0h8" },
];

export function ThemeToggle({ compact = false }: { compact?: boolean }) {
  // Wave 42: read the preference as an external store (DOM dataset +
  // localStorage) instead of setState-in-effect — no cascading render,
  // and header/Account toggles now stay in sync with each other.
  const pref = useSyncExternalStore<ThemePreference | null>(
    subscribePreference,
    currentPreference,
    () => null,
  );

  // Apply a preference that arrived from another tab (storage event)
  // to this tab's <html>; same-tab clicks already applied it.
  useEffect(() => {
    if (!pref) return;
    document.documentElement.dataset.theme = resolveTheme(pref);
    document.documentElement.dataset.themePref = pref;
  }, [pref]);

  useEffect(() => {
    if (pref !== "system") return;
    const media = window.matchMedia("(prefers-color-scheme: light)");
    const onChange = () => {
      document.documentElement.dataset.theme = resolveTheme("system");
    };
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [pref]);

  function choose(next: ThemePreference) {
    applyPreference(next);
  }

  const current = OPTIONS.find((o) => o.value === pref) ?? OPTIONS[1];
  const next = OPTIONS[(OPTIONS.indexOf(current) + 1) % OPTIONS.length];
  return (
    <>
    {compact ? (
      // Wave 73: one 44px cycle button on phones instead of three
      // segments; label names current + next so the tap is predictable.
      <button
        type="button"
        aria-label={`Theme: ${current.label}. Switch to ${next.label}`}
        title={`Theme: ${current.label}. Switch to ${next.label}`}
        onClick={() => choose(next.value)}
        className="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-full border border-stroke bg-surface text-foreground md:hidden"
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <path d={current.icon} />
        </svg>
      </button>
    ) : null}
    <div
      role="group"
      aria-label="Theme"
      className={`${compact ? "hidden md:inline-flex" : "inline-flex"} items-center gap-0.5 rounded-full border border-stroke bg-surface p-0.5`}
    >
      {OPTIONS.map((option) => {
        const active = pref === option.value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={active}
            aria-label={option.label}
            title={option.label}
            onClick={() => choose(option.value)}
            className={`inline-flex min-h-11 items-center gap-1.5 rounded-full px-2.5 text-xs ${compact ? "sm:px-3" : "px-3"} ${
              active
                ? "bg-surface-3 font-semibold text-foreground shadow-[var(--card-shadow)]"
                : "text-muted hover:bg-surface-2 hover:text-foreground"
            }`}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-3.5 w-3.5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d={option.icon} />
            </svg>
            {/* Wave 56: compact = icon-only under sm so language +
                theme toggles fit one row at 360/390px (login). */}
            <span className={compact ? "hidden sm:inline" : undefined}>{option.label}</span>
          </button>
        );
      })}
    </div>
    </>
  );
}
