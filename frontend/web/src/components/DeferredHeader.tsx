"use client";

import { useEffect, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

/**
 * Wave 71 deferred header bell.
 *
 * The notification bell (dropdown, polling, mark-read —
 * ~10.7kB source plus lib/notifications) rode in the shared panel
 * shell chunk of EVERY route, although it is opened on a fraction
 * of visits. Same pattern as DeferredChrome (Wave 21): a same-size
 * placeholder button paints immediately, the real bell chunk loads
 * on hover/focus/click or on idle (1.2s cap, so the unread badge
 * still appears promptly), and an early click opens the panel as
 * soon as the chunk lands instead of being swallowed.
 */
const NotificationBell = dynamic(
  () => import("./NotificationBell").then((m) => m.NotificationBell),
  { ssr: false },
);

export function DeferredBell({ zone }: { zone: string }) {
  const [locale] = useLocale();
  const [mounted, setMounted] = useState(false);
  const [openOnMount, setOpenOnMount] = useState(false);
  const hadFocus = useRef(false);
  const wrap = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (mounted) return;
    if (typeof window.requestIdleCallback === "function") {
      const id = window.requestIdleCallback(() => setMounted(true), { timeout: 1200 });
      return () => window.cancelIdleCallback(id);
    }
    const id = window.setTimeout(() => setMounted(true), 600);
    return () => window.clearTimeout(id);
  }, [mounted]);

  // Early keyboard focus: the dynamic chunk lands after `mounted`
  // flips, so wait for the real button and restore focus to it —
  // the placeholder swap must not drop focus to <body>. (An early
  // click instead mounts the bell with initialOpen.)
  useEffect(() => {
    if (!mounted || !hadFocus.current || openOnMount) return;
    let tries = 0;
    const timer = window.setInterval(() => {
      const button = wrap.current?.querySelector<HTMLButtonElement>("button");
      if (button) {
        window.clearInterval(timer);
        button.focus();
        hadFocus.current = false;
      } else if (++tries > 50) {
        window.clearInterval(timer);
        hadFocus.current = false;
      }
    }, 100);
    return () => window.clearInterval(timer);
  }, [mounted, openOnMount]);

  if (mounted) {
    return (
      <div ref={wrap}>
        <NotificationBell zone={zone} initialOpen={openOnMount} />
      </div>
    );
  }
  return (
    <button
      type="button"
      className="action relative !px-3"
      aria-haspopup="true"
      aria-expanded={false}
      aria-label={t(locale, "notifications")}
      onMouseEnter={() => setMounted(true)}
      onFocus={() => { hadFocus.current = true; setMounted(true); }}
      onClick={() => {
        setOpenOnMount(true);
        setMounted(true);
      }}
    >
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
        <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
      </svg>
    </button>
  );
}
