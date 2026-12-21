"use client";

import { useEffect, useRef, useState } from "react";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

const STEP_KEYS = ["wfDraft", "wfMedia", "wfSchedule", "wfPublish", "wfComments", "wfMeasure"] as const;
const STEP_EN: Record<(typeof STEP_KEYS)[number], string> = {
  wfDraft: "Draft content", wfMedia: "Prepare media", wfSchedule: "Schedule",
  wfPublish: "Publish", wfComments: "Review comments", wfMeasure: "Measure results",
};

export function AgentWorkflow() {
  const [locale] = useLocale();
  const [open, setOpen] = useState(false);
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    if (!open || !list.current) return;
    const root = list.current;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let disposed = false;
    let revert: (() => void) | undefined;
    async function play() {
      if (reducedMotion.matches) return;
      const { animate, createScope, stagger } = await import("animejs");
      if (disposed || reducedMotion.matches) return;
      const scope = createScope({ root }).add(() => {
        animate("li", {
          opacity: [0, 1],
          y: [6, 0],
          duration: 160,
          delay: stagger(32),
        });
      });
      revert = () => scope.revert();
    }
    void play().catch(() => {});
    const stopMotion = () => {
      if (reducedMotion.matches) revert?.();
    };
    reducedMotion.addEventListener("change", stopMotion);
    return () => {
      disposed = true;
      revert?.();
      reducedMotion.removeEventListener("change", stopMotion);
    };
  }, [open]);

  return (
    <details className="panel group" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-3 font-medium [&::-webkit-details-marker]:hidden">
        {td(locale, "howAgentsWork", "How agents work")}
        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-muted transition-transform duration-160 group-open:rotate-180 motion-reduce:transition-none" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m5 9 7 7 7-7" /></svg>
      </summary>
      <ol ref={list} className="mt-3 grid gap-2.5 text-sm text-foreground/80 sm:grid-cols-2 xl:grid-cols-3">
        {STEP_KEYS.map((step, i) => (
          <li key={step} className="flex items-center gap-2.5 rounded-xl border border-stroke bg-inset px-3 py-2.5">
            <span aria-hidden="true" className="ds-nums flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-stroke-2 text-[11px] font-semibold text-muted">{i + 1}</span>
            {td(locale, step, STEP_EN[step])}
          </li>
        ))}
      </ol>
      <p className="ds-meta mt-4">{td(locale, "wfModeNote", "The publishing mode controls whether scheduled posts need your approval.")}</p>
    </details>
  );
}
