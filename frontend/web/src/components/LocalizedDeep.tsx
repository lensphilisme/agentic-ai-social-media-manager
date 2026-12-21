"use client";

/**
 * Wave 80: deep-body string for server-rendered page headers
 * (agents/scheduler/notifications TopBar titles + intros), where
 * the page itself cannot read the device locale. Client surfaces
 * call td() directly; this is only the server-page bridge. Renders
 * English until the ES/HT lazy pack lands, then re-renders via
 * useLocale like every other localized surface.
 */
import { useLocale } from "@/components/useLocale";
import { td } from "@/lib/i18n-deep";

export function DT({ k, en, vars }: {
  k: string;
  en: string;
  vars?: Record<string, string>;
}) {
  const [locale] = useLocale();
  return <>{td(locale, k, en, vars)}</>;
}
