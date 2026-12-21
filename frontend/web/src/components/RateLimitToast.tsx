"use client";

import { useEffect, useRef, useState } from "react";

/**
 * "Too many requests — retrying…" toast.
 *
 * lib/api.ts retries rate-limited (429) reads with backoff and fires a
 * window "api-rate-limited" event; this listens and shows a transient
 * notice above the mobile bottom nav so a 429 never reads as a logout
 * or a hung page (2026-12-12 mobile audit, item 20).
 */
export function RateLimitToast() {
  const [visible, setVisible] = useState(false);
  const [retrySeconds, setRetrySeconds] = useState<number | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const onLimited = (event: Event) => {
      const seconds = (event as CustomEvent<{ retrySeconds?: number | null }>).detail?.retrySeconds;
      setRetrySeconds(typeof seconds === "number" && seconds > 0 ? seconds : null);
      setVisible(true);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => setVisible(false), 4000);
    };
    window.addEventListener("api-rate-limited", onLimited);
    return () => {
      window.removeEventListener("api-rate-limited", onLimited);
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  // Wave 100: live region pre-exists (wave 79 pattern) and the toast
  // is pointer-events-none — it sat bottom-centre over Publish/Next
  // and swallowed the click. It has no controls to reach.
  return (
    <div aria-live="polite" data-banner-live="">
      {visible ? (
        <div data-rate-toast="" className="pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.75rem)] z-50 mx-auto max-w-sm rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-toast px-4 py-3 text-center text-sm text-warning shadow-lg md:bottom-6">
          {retrySeconds
            ? `Too many requests — retrying in about ${retrySeconds}s…`
            : "Too many requests — retrying…"}
        </div>
      ) : null}
    </div>
  );
}

/**
 * Offline banner (Wave 21): the browser's online/offline events plus
 * the api layer's "api-offline" signal (a request attempted while
 * offline). Stays until the connection returns, then confirms briefly
 * so the user knows queued-looking actions can be retried. Nothing is
 * queued or sent automatically — copy says so.
 */
export function OfflineBanner() {
  const [offline, setOffline] = useState(false);
  const [backOnline, setBackOnline] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const goOffline = () => {
      setOffline(true);
      setBackOnline(false);
    };
    const goOnline = () => {
      setOffline((was) => {
        if (was) {
          setBackOnline(true);
          if (timer.current) clearTimeout(timer.current);
          timer.current = setTimeout(() => setBackOnline(false), 4000);
        }
        return false;
      });
    };
    if (navigator.onLine === false) goOffline();
    window.addEventListener("offline", goOffline);
    window.addEventListener("api-offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("api-offline", goOffline);
      window.removeEventListener("online", goOnline);
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  // Wave 100: pre-existing live region + pointer-events-none (the
  // offline banner persists, so it must never cover a primary action
  // for the whole outage; it has no controls).
  return (
    <div aria-live="polite" data-banner-live="">
    {offline || backOnline ? (
    <div
      data-offline-banner=""
      className={`pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.75rem)] z-50 mx-auto max-w-md rounded-xl border px-4 py-3 text-center text-sm shadow-lg md:bottom-6 ${
        offline
          ? "border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-toast text-warning"
          : "border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-toast text-success"
      }`}
    >
      {offline
        ? "You are offline. Changes will not save until you reconnect — nothing is queued."
        : "Back online. You can retry anything that failed."}
    </div>
    ) : null}
    </div>
  );
}

/**
 * "Waking up" banner (Wave 58): lib/api.ts fires api-slow when a
 * request is still pending after 4s — on free hosting that usually
 * means the backend slept and is waking (~40s), not that anything is
 * broken. Says so with a live elapsed count instead of leaving a bare
 * spinner, and clears the moment the last slow request settles.
 * Mounted in the root layout so login gets it too (the first sign-in
 * of the day is the classic cold start). Stacks above the offline /
 * rate-limit toasts, which share the bottom slot.
 */
export function SlowBackendBanner() {
  const [pending, setPending] = useState<ReadonlySet<number>>(new Set());
  const [elapsed, setElapsed] = useState(0);
  const since = useRef<number | null>(null);

  useEffect(() => {
    const onSlow = (event: Event) => {
      const id = (event as CustomEvent<{ id?: number }>).detail?.id;
      if (typeof id !== "number") return;
      if (since.current === null) { since.current = Date.now() - 4000; setElapsed(4); }
      setPending((cur) => new Set(cur).add(id));
    };
    const onDone = (event: Event) => {
      const id = (event as CustomEvent<{ id?: number }>).detail?.id;
      if (typeof id !== "number") return;
      setPending((cur) => {
        if (!cur.has(id)) return cur;
        const next = new Set(cur);
        next.delete(id);
        if (next.size === 0) since.current = null;
        return next;
      });
    };
    window.addEventListener("api-slow", onSlow);
    window.addEventListener("api-slow-done", onDone);
    return () => {
      window.removeEventListener("api-slow", onSlow);
      window.removeEventListener("api-slow-done", onDone);
    };
  }, []);

  useEffect(() => {
    if (pending.size === 0) return;
    const timer = window.setInterval(() => {
      if (since.current !== null) {
        setElapsed(Math.max(4, Math.round((Date.now() - since.current) / 1000)));
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [pending.size]);

  // Wave 100: pre-existing live region + pointer-events-none; the
  // per-second elapsed tick is aria-hidden with one static SR line,
  // so a screen reader hears the state once, not every second.
  return (
    <div aria-live="polite" data-banner-live="">
    {pending.size > 0 ? (
    <div
      data-slow-banner=""
      className="pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+7.75rem)] z-50 mx-auto max-w-md rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-toast px-4 py-3 text-center text-sm text-warning shadow-lg md:bottom-[7.75rem]"
    >
      <span className="sr-only">Still working — the server may be waking up after sleeping. Keep this page open.</span>
      <span aria-hidden="true">{elapsed < 15
        ? `Still working (${elapsed}s) — the server may be waking up after sleeping. Keep this page open.`
        : `Waking the server up (${elapsed}s) — free hosting sleeps when idle, so the first load can take up to a minute. Nothing is lost; keep this page open.`}</span>
    </div>
    ) : null}
    </div>
  );
}

