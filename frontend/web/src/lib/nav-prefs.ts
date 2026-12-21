"use client";

/**
 * Wave 13A navigation preferences, remembered on this device:
 * pinned (favorite) destinations, recently visited destinations, and
 * generic stored UI defaults (filters etc.). localStorage only — no
 * backend round-trip, works offline, per-device by design.
 *
 * Wave 97: read through useSyncExternalStore (localStorage is the
 * external store) instead of adopting values in an effect. The server
 * snapshot is the empty/initial value, so SSR and first paint agree;
 * React then re-renders with the stored value after hydration.
 */
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";

const FAVORITES_KEY = "agentic:favorites";
const RECENTS_KEY = "agentic:recents";
const EVENT = "agentic:nav-prefs";
const EMPTY_LIST: string[] = [];

function readRaw(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function readList(key: string): string[] {
  try {
    const raw = window.localStorage.getItem(key);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === "string") : [];
  } catch {
    return [];
  }
}

function parseList(raw: string | null): string[] {
  if (raw === null) return EMPTY_LIST;
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((v): v is string => typeof v === "string") : EMPTY_LIST;
  } catch {
    return EMPTY_LIST;
  }
}

function writeList(key: string, values: string[]) {
  try {
    window.localStorage.setItem(key, JSON.stringify(values));
  } catch {
    /* private mode etc. — preferences just won't persist */
  }
  window.dispatchEvent(new Event(EVENT));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

function useStoredList(key: string): string[] {
  // Snapshot is the raw string (stable identity); parse once per value.
  const raw = useSyncExternalStore(
    subscribe,
    () => readRaw(key),
    () => null,
  );
  return useMemo(() => parseList(raw), [raw]);
}

export function useFavorites(): string[] {
  return useStoredList(FAVORITES_KEY);
}

export function useRecents(): string[] {
  return useStoredList(RECENTS_KEY);
}

export function toggleFavorite(href: string) {
  const current = readList(FAVORITES_KEY);
  writeList(
    FAVORITES_KEY,
    current.includes(href) ? current.filter((h) => h !== href) : [...current, href].slice(-8),
  );
}

export function recordRecent(href: string) {
  const current = readList(RECENTS_KEY).filter((h) => h !== href);
  writeList(RECENTS_KEY, [href, ...current].slice(0, 6));
}

/**
 * A useState whose value is remembered across visits. Renders the
 * initial value first (SSR-safe), then adopts the stored one.
 * `skipLoad` lets an explicit URL parameter win over the memory.
 */
export function useStoredState<T>(
  key: string,
  initial: T,
  options?: { skipLoad?: boolean },
): [T, (next: T | ((prev: T) => T)) => void] {
  // Decided at first render, as before: a later flip must not adopt.
  const [skipLoad] = useState(options?.skipLoad ?? false);
  const raw = useSyncExternalStore(
    subscribe,
    () => readRaw(key),
    () => null,
  );
  const stored = useMemo((): { ok: boolean; value: T | undefined } => {
    if (skipLoad || raw === null) return { ok: false, value: undefined };
    try {
      return { ok: true, value: JSON.parse(raw) as T };
    } catch {
      return { ok: false, value: undefined };
    }
  }, [raw, skipLoad]);
  // A value set in this session wins over the stored snapshot (and is
  // what lets skipLoad callers still update). Tagged with its key so a
  // key change falls back to that key's stored value.
  const [local, setLocal] = useState<{ key: string; value: T } | null>(null);
  const value = local !== null && local.key === key ? local.value : stored.ok ? (stored.value as T) : initial;
  const valueRef = useRef(value);
  useEffect(() => {
    valueRef.current = value;
  }, [value]);
  const set = useCallback(
    (next: T | ((prev: T) => T)) => {
      const resolved =
        typeof next === "function" ? (next as (p: T) => T)(valueRef.current) : next;
      valueRef.current = resolved;
      setLocal({ key, value: resolved });
      try {
        window.localStorage.setItem(key, JSON.stringify(resolved));
      } catch {
        /* ignore */
      }
      window.dispatchEvent(new Event(EVENT));
    },
    [key],
  );
  return [value, set];
}
