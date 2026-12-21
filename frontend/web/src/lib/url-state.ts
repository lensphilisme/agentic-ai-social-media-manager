"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Wave 60: one URL-state contract for every tabbed/filtered surface.
 *
 * - A valid ?param= on first load wins (deep link / copy-link).
 * - Switching state pushState()s the new value (other params and the
 *   hash are preserved), so Back/Forward restore the exact view
 *   instead of leaving the page — replaceState broke that.
 * - An invalid value falls back to the surface default and is scrubbed
 *   from the URL (replaceState) so a copied link never perpetuates it.
 * - No full navigation: content is already client-side, so switching
 *   must not refetch the page or jump the scroll position.
 */

/** Apply param updates to the current URL; null deletes. No-op when
 *  the URL would not change (avoids duplicate history entries). */
export function writeUrlParams(
  updates: Record<string, string | null>,
  mode: "push" | "replace" = "push",
) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(updates)) {
    if (value === null || value === "") url.searchParams.delete(key);
    else url.searchParams.set(key, value);
  }
  if (url.href === window.location.href) return;
  if (mode === "push") window.history.pushState(null, "", url);
  else window.history.replaceState(null, "", url);
}

export function readUrlParam(param: string): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get(param);
}

/**
 * Tab/filter state mirrored in one search param.
 *
 * `initial` is the server/default value (already validated from the
 * URL where the page reads searchParams server-side). On mount a
 * valid URL value that differs is adopted — this is what makes
 * client-only surfaces (Account) honor ?tab= on first load without a
 * hydration mismatch. `omitWhen` keeps the default view's URL clean
 * (e.g. ?filter=all is written as no param); Back to a param-less
 * entry restores `initial`.
 */
export function useUrlState<T extends string>(
  param: string,
  allowed: readonly T[],
  initial: T,
  options?: {
    omitWhen?: T;
    /** Extra params to write alongside (null deletes), e.g. dropping
     *  a stale ?post= when leaving the Studio Saved tab. */
    extraOnChange?: (value: T) => Record<string, string | null>;
    /** Wave 64: value for a param-less/invalid entry when it differs
     *  from `initial` (calendar: phones open on week, desktop month —
     *  Back to the opening param-less entry must restore the phone
     *  default, not the SSR initial). Client-only; never called
     *  during render. */
    fallback?: () => T;
  },
): [T, (value: T) => void, (value: T) => void] {
  const [value, setValue] = useState<T>(initial);
  const initialRef = useRef(initial);
  const allowedRef = useRef(allowed);
  const extraRef = useRef(options?.extraOnChange);
  const fallbackRef = useRef(options?.fallback);
  const omitWhen = options?.omitWhen;
  useEffect(() => {
    allowedRef.current = allowed;
    extraRef.current = options?.extraOnChange;
    fallbackRef.current = options?.fallback;
  });

  useEffect(() => {
    const adopt = () => {
      const raw = readUrlParam(param);
      if (raw !== null && (allowedRef.current as readonly string[]).includes(raw)) {
        setValue(raw as T);
      } else {
        if (raw !== null) writeUrlParams({ [param]: null }, "replace");
        setValue(fallbackRef.current ? fallbackRef.current() : initialRef.current);
      }
    };
    // Deferred like useStoredState: SSR/first paint agree, then the
    // deep link is adopted before the user can interact.
    const timer = window.setTimeout(adopt, 0);
    const onPopState = () => adopt();
    window.addEventListener("popstate", onPopState);
    return () => {
      window.clearTimeout(timer);
      window.removeEventListener("popstate", onPopState);
    };
  }, [param]);

  const set = useCallback(
    (next: T) => {
      setValue(next);
      writeUrlParams({
        [param]: next === omitWhen ? null : next,
        ...(extraRef.current ? extraRef.current(next) : {}),
      });
    },
    [param, omitWhen],
  );
  // Third return: adopt a value without touching history (session/
  // stored-view restore on load must not add a Back step).
  const setLocal = useCallback((next: T) => setValue(next), []);
  return [value, set, setLocal];
}

/**
 * Wave 64: free-form URL state (search text, calendar anchor date) —
 * same contract as useUrlState, but validity is a predicate instead
 * of an allow-list. `validate` returns the value to adopt (it may
 * normalize, e.g. cap length; a normalized value is written back via
 * replaceState) or null for invalid, which falls back to `initial`
 * and is scrubbed. `debounceMs` delays the history push while typing
 * so search does not flood Back with one entry per keystroke; a
 * pending write is cancelled by popstate (Back wins over a half-typed
 * query) and by an immediate set (Escape-clear, keyword tap).
 */
export function useUrlValueState(
  param: string,
  validate: (raw: string) => string | null,
  initial: string,
  options?: {
    omitWhen?: string;
    debounceMs?: number;
  },
): [string, (value: string, opts?: { immediate?: boolean }) => void, (value: string) => void] {
  const [value, setValue] = useState(initial);
  const initialRef = useRef(initial);
  const validateRef = useRef(validate);
  const omitWhen = options?.omitWhen;
  const debounceMs = options?.debounceMs ?? 0;
  const timerRef = useRef<number | null>(null);
  useEffect(() => {
    validateRef.current = validate;
  });

  useEffect(() => {
    const adopt = () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      const raw = readUrlParam(param);
      if (raw === null) {
        setValue(initialRef.current);
        return;
      }
      const valid = validateRef.current(raw);
      if (valid === null) {
        writeUrlParams({ [param]: null }, "replace");
        setValue(initialRef.current);
      } else {
        if (valid !== raw) {
          writeUrlParams({ [param]: valid === omitWhen ? null : valid }, "replace");
        }
        setValue(valid);
      }
    };
    const timer = window.setTimeout(adopt, 0);
    window.addEventListener("popstate", adopt);
    return () => {
      window.clearTimeout(timer);
      if (timerRef.current !== null) window.clearTimeout(timerRef.current);
      window.removeEventListener("popstate", adopt);
    };
  }, [param, omitWhen]);

  const set = useCallback(
    (next: string, opts?: { immediate?: boolean }) => {
      setValue(next);
      const write = () => {
        timerRef.current = null;
        writeUrlParams({ [param]: next === omitWhen ? null : next });
      };
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
        timerRef.current = null;
      }
      if (debounceMs > 0 && !opts?.immediate) {
        timerRef.current = window.setTimeout(write, debounceMs);
      } else {
        write();
      }
    },
    [param, omitWhen, debounceMs],
  );
  const setLocal = useCallback((next: string) => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    setValue(next);
  }, []);
  return [value, set, setLocal];
}
