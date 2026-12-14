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
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const onLimited = () => {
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

  if (!visible) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+0.75rem)] z-50 mx-auto max-w-sm rounded-xl border border-amber-400/40 bg-[#1a1608]/95 px-4 py-3 text-center text-sm text-amber-100 shadow-lg md:bottom-6"
    >
      Too many requests — retrying…
    </div>
  );
}
