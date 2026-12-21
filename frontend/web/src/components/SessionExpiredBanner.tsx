"use client";

import { useEffect, useState } from "react";
import { createPortal } from "react-dom";

/**
 * Session-expired banner (Wave 76): lib/api.ts fires
 * "api-session-expired" on a mid-work 401. Unlike the transient toasts
 * this stays until dismissed — the user must act — and its sign-in
 * link carries ?next= back to the exact view (path+query) they were
 * on, where autosaved drafts (agent/influencer/studio forms) restore.
 * Copy is honest about what is kept: drafts on this device, not
 * unsaved server state. Wave 100: the banner body is
 * pointer-events-none (only its link/button take clicks) — it
 * persists until dismissed and must not block the page under it.
 */
export function SessionExpiredBanner() {
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    const onExpired = () => setVisible(true);
    window.addEventListener("api-session-expired", onExpired);
    return () => window.removeEventListener("api-session-expired", onExpired);
  }, []);
  if (!visible) return null;
  // Portal to body: mounted inside the sticky header (DeferredChrome),
  // whose backdrop-filter would otherwise become the containing block
  // for position:fixed and let the banner scroll away with the page.
  const here = window.location.pathname + window.location.search;
  const signIn = `/login?next=${encodeURIComponent(here)}`;
  return createPortal(
    <div
      role="alert"
      data-session-banner=""
      className="pointer-events-none fixed inset-x-4 bottom-[calc(var(--mobile-nav-h)+env(safe-area-inset-bottom,0px)+7.75rem)] z-[60] mx-auto max-w-md rounded-xl border border-[color-mix(in_srgb,var(--warning)_45%,transparent)] bg-toast px-4 py-3 text-sm text-warning shadow-lg md:bottom-[7.75rem] [&_a]:pointer-events-auto [&_button]:pointer-events-auto"
    >
      <p className="font-medium">Your session expired.</p>
      <p className="mt-1 text-foreground/80">
        Drafts autosaved on this device are kept. Sign in again to return
        to this page and pick up where you left off.
      </p>
      <div className="mt-2 flex flex-wrap gap-2">
        <a
          href={signIn}
          className="inline-flex min-h-11 items-center rounded-lg border border-stroke bg-surface px-3 font-medium text-foreground hover:bg-surface-2"
        >
          Sign in again
        </a>
        <button
          type="button"
          onClick={() => setVisible(false)}
          className="min-h-11 rounded-lg px-3 text-foreground/75 hover:bg-surface-2"
        >
          Stay on this page
        </button>
      </div>
    </div>,
    document.body,
  );
}
