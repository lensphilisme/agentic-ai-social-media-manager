"use client";

import { useEffect, useRef, useState } from "react";
import { retryAfterMs } from "@/lib/api";

/**
 * Template preview that only loads when it is about to scroll into view.
 *
 * Wave 21 preview economy (template picker / Templates page):
 * - Blob cache: a preview fetched once is reused across tab switches,
 *   picker reopen, and duplicate cards instead of refetching (and
 *   re-rendering server-side) every mount. LRU-capped at 60 entries;
 *   evicted object URLs are revoked. The cache owns the URL — cards
 *   no longer revoke on unmount, which used to break the next mount.
 * - Concurrency cap: at most 4 preview fetches in flight. Opening a
 *   28-template family used to fire 28 simultaneous render requests,
 *   which is how the picker earned itself 429s on a free tier.
 * - One retry on 429/5xx honouring Retry-After, then the honest
 *   "Preview unavailable" placeholder.
 */

const MAX_CONCURRENT = 4;
const CACHE_LIMIT = 60;
const cache = new Map<string, string>(); // path -> object URL (LRU order)
const inFlight = new Map<string, Promise<string>>();
let active = 0;
const waiters: (() => void)[] = [];

function cacheGet(path: string): string | null {
  const hit = cache.get(path);
  if (!hit) return null;
  cache.delete(path);
  cache.set(path, hit); // refresh LRU position
  return hit;
}

function cacheSet(path: string, url: string) {
  cache.set(path, url);
  while (cache.size > CACHE_LIMIT) {
    const oldest = cache.keys().next().value as string;
    const evicted = cache.get(oldest);
    cache.delete(oldest);
    if (evicted) URL.revokeObjectURL(evicted);
  }
}

async function acquire(): Promise<void> {
  if (active < MAX_CONCURRENT) {
    active++;
    return;
  }
  await new Promise<void>((resolve) => waiters.push(resolve));
  active++;
}

function release() {
  active--;
  waiters.shift()?.();
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function fetchPreview(path: string): Promise<string> {
  const cached = cacheGet(path);
  if (cached) return cached;
  const existing = inFlight.get(path);
  if (existing) return existing;
  const promise = (async () => {
    await acquire();
    try {
      for (let attempt = 0; ; attempt++) {
        const res = await fetch(`/api/backend${path}`, {
          credentials: "same-origin",
          cache: "no-store",
          // Wave 58: no timeout meant a dead/cold backend held a
          // semaphore slot forever and every later preview queued
          // behind it as a permanent "Loading preview…".
          signal: AbortSignal.timeout(60000),
        });
        if (res.ok) {
          const url = URL.createObjectURL(await res.blob());
          cacheSet(path, url);
          return url;
        }
        const retryable = res.status === 429 || res.status >= 500;
        if (!retryable || attempt >= 1) throw new Error(String(res.status));
        await sleep(Math.max(retryAfterMs(res.headers.get("retry-after")) ?? 0, 800));
      }
    } finally {
      release();
      inFlight.delete(path);
    }
  })();
  inFlight.set(path, promise);
  return promise;
}

/** Test/observability hook: how many previews are cached right now. */
export function previewCacheSize(): number {
  return cache.size;
}

export function LazyPreviewImage({
  path,
  alt,
  className = "",
  placeholderClassName = "",
  unavailableText = "Preview unavailable",
}: {
  /** Backend path, e.g. "/templates/quote/preview?text=…". */
  path: string;
  alt: string;
  className?: string;
  placeholderClassName?: string;
  unavailableText?: string;
}) {
  const hostRef = useRef<HTMLSpanElement | null>(null);
  const [visible, setVisible] = useState(false);
  const [loaded, setLoaded] = useState<{ path: string; url: string } | null>(null);
  const [failedPath, setFailedPath] = useState<string | null>(null);
  // Derived, not effect-synced: a cached preview paints on first
  // render, and a path change never shows the previous image.
  const src = loaded?.path === path ? loaded.url : cacheGet(path);
  const failed = failedPath === path;

  useEffect(() => {
    const host = hostRef.current;
    if (!host || visible || src) return;
    if (typeof IntersectionObserver === "undefined") {
      const fallback = window.setTimeout(() => setVisible(true), 0);
      return () => window.clearTimeout(fallback);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "600px 0px" },
    );
    observer.observe(host);
    return () => observer.disconnect();
  }, [visible, src]);

  useEffect(() => {
    if (cacheGet(path) || !visible) return;
    let cancelled = false;
    fetchPreview(path)
      .then((url) => {
        if (!cancelled) setLoaded({ path, url });
      })
      .catch(() => {
        if (!cancelled) setFailedPath(path);
      });
    return () => {
      cancelled = true;
    };
  }, [visible, path]);

  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img src={src} alt={alt} className={className} loading="lazy" decoding="async" />
    );
  }
  return (
    <span
      ref={hostRef}
      role="img"
      aria-label={failed ? unavailableText : `${alt} (loading)`}
      className={`flex items-center justify-center border border-stroke bg-inset px-2 text-center text-sm text-muted ${failed ? "" : "preview-shimmer"} ${placeholderClassName}`}
    >
      {failed ? unavailableText : "Loading preview…"}
    </span>
  );
}
