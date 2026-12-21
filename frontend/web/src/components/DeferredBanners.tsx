"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";

/**
 * Wave 113 deferred event banners.
 *
 * RateLimitToast + OfflineBanner + SlowBackendBanner only ever show
 * after a window event (api-rate-limited / offline / api-offline /
 * api-slow), yet their code rode in the sync JS of EVERY route via
 * the root + panel layouts. This tiny shim registers the listeners
 * immediately (same hydration point as the banners themselves did,
 * so no event that was caught before is lost), buffers anything
 * that fires before the real chunk lands, and lazy-loads the banner
 * module on the first relevant event — or on idle, so the
 * pre-existing aria-live regions (Wave 100) are in place long before
 * a typical slow/offline moment. Buffered events are re-dispatched
 * once the banners mount, in order, so a 429/offline/slow signal
 * from the first paint still shows instead of being swallowed.
 */
const RateLimitToast = dynamic(
  () => import("./RateLimitToast").then((m) => m.RateLimitToast),
  { ssr: false },
);
const OfflineBanner = dynamic(
  () => import("./RateLimitToast").then((m) => m.OfflineBanner),
  { ssr: false },
);
const SlowBackendBanner = dynamic(
  () => import("./RateLimitToast").then((m) => m.SlowBackendBanner),
  { ssr: false },
);

const BANNER_EVENTS = [
  "api-rate-limited",
  "offline",
  "online",
  "api-offline",
  "api-slow",
  "api-slow-done",
] as const;

type Buffered = { type: string; detail: unknown };

export function DeferredBanners() {
  const [mounted, setMounted] = useState(false);
  const mountedRef = useRef(false);
  // True once the real banners' listeners are attached (their live
  // regions are in the DOM). Until then every banner event is
  // buffered — including ones that fire while the chunk is in
  // flight after an idle/event mount decision.
  const liveRef = useRef(false);
  const bufferRef = useRef<Buffered[]>([]);

  useEffect(() => {
    const mount = () => {
      if (!mountedRef.current) {
        mountedRef.current = true;
        setMounted(true);
      }
    };
    const onEvent = (event: Event) => {
      if (liveRef.current) return; // real banners own it now
      bufferRef.current.push({
        type: event.type,
        detail: (event as CustomEvent<unknown>).detail,
      });
      mount();
    };
    for (const type of BANNER_EVENTS) window.addEventListener(type, onEvent);
    // Already offline at first paint: OfflineBanner checks
    // navigator.onLine on mount, but only once its chunk lands —
    // mount now so the banner is not delayed to idle.
    if (navigator.onLine === false) mount();
    // Idle mount (1.2s cap, DeferredBell pattern) so the live
    // regions pre-exist; the chunk is small and off the sync path.
    let idleId: number | undefined;
    let timerId: number | undefined;
    if (typeof window.requestIdleCallback === "function") {
      idleId = window.requestIdleCallback(mount, { timeout: 1200 });
    } else {
      timerId = window.setTimeout(mount, 600);
    }
    return () => {
      for (const type of BANNER_EVENTS) window.removeEventListener(type, onEvent);
      if (idleId !== undefined) window.cancelIdleCallback(idleId);
      if (timerId !== undefined) window.clearTimeout(timerId);
    };
  }, []);

  // Replay buffered events after the banners' own listeners attach.
  // The dynamic chunk resolves async, so poll briefly until the
  // banner live regions exist, then re-dispatch in original order.
  useEffect(() => {
    if (!mounted) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      const ready = document.querySelector("[data-banner-live]");
      // Banners render empty live regions until an event; presence
      // of any region means listeners are attached. If none ever
      // appears (chunk failed), stop rather than spin — the next
      // real event reaches the banners directly if they did load.
      if (ready || ++tries > 50) {
        window.clearInterval(timer);
        liveRef.current = true;
        const buffered = bufferRef.current;
        bufferRef.current = [];
        for (const { type, detail } of buffered) {
          window.dispatchEvent(
            detail === undefined
              ? new Event(type)
              : new CustomEvent(type, { detail }),
          );
        }
      }
    }, 100);
    return () => window.clearInterval(timer);
  }, [mounted]);

  if (!mounted) return null;
  return (
    <>
      <RateLimitToast />
      <OfflineBanner />
      <SlowBackendBanner />
    </>
  );
}
