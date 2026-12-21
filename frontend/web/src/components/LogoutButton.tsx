"use client";

import { apiPostJson, clearSessionCache } from "@/lib/api";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { t } from "@/lib/i18n";
import { useLocale } from "./useLocale";

export function LogoutButton() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [locale] = useLocale();
  const busyRef = useRef(false);
  const signOut = useCallback(async () => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    try { await apiPostJson("/auth/logout", {}); }
    finally { clearSessionCache(); router.replace("/login"); router.refresh(); setBusy(false); busyRef.current = false; }
  }, [router]);
  // Wave 73: on phones Sign out lives in the More drawer. The drawer
  // fires this event instead of importing this button — importing it
  // into MobileNav dragged lib/api into the sync shell chunk and
  // reshuffled scheduler under its perf headroom. This button stays
  // mounted in the layout (visually desktop-only) and answers.
  useEffect(() => {
    const onEvent = () => { void signOut(); };
    window.addEventListener("agentic:sign-out", onEvent);
    return () => window.removeEventListener("agentic:sign-out", onEvent);
  }, [signOut]);
  return <button className="inline-flex min-h-11 items-center gap-1.5 rounded-lg px-2.5 font-medium text-foreground/85 underline-offset-4 hover:bg-surface-2 hover:text-foreground hover:underline" disabled={busy} aria-busy={busy || undefined} onClick={() => { void signOut(); }}>{busy ? <span aria-hidden="true" className="ds-spinner" /> : null}{t(locale, busy ? "signingOut" : "signOut")}</button>;
}
