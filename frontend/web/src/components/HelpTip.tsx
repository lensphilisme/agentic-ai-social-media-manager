"use client";

import { useEffect, useId, useRef, useState } from "react";
import { openHelp } from "@/lib/help-open";

/**
 * Wave 23 accessible tooltip: a small "?" button that explains one
 * control in place (hover, focus, or tap), Esc closes, and an
 * optional "More help" link opens the Help Center on the full topic.
 * Before this, explanations were native `title=` only — invisible on
 * touch and to keyboard/screen-reader users.
 */
export function HelpTip({
  label,
  text,
  topic,
}: {
  /** What is being explained, e.g. "Clone". */
  label: string;
  text: string;
  /** Help Center topic id for the full answer. */
  topic?: string;
}) {
  const [open, setOpen] = useState(false);
  const tipId = useId();
  const wrapRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      setOpen(false);
      // Wave 79: Esc from the "More help" button unmounted the
      // focused element and dropped focus to <body>. Return focus
      // to the trigger — but only when focus was inside the tip,
      // so Esc elsewhere (hover-open tip) never steals focus.
      if (wrapRef.current?.contains(document.activeElement)) {
        wrapRef.current.querySelector("button")?.focus();
      }
    }
    function onPointer(event: PointerEvent) {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onPointer);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onPointer);
    };
  }, [open ]);

  return (
    <span
      ref={wrapRef}
      className="relative inline-flex align-middle"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={`Help: ${label}`}
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
        className="relative flex h-6 w-6 items-center justify-center rounded-full border border-stroke-2 text-[11px] font-semibold text-muted after:absolute after:-inset-2.5 after:content-[''] hover:bg-surface-2 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2"
        onClick={() => setOpen((v) => !v)}
        onFocus={() => setOpen(true)}
        onBlur={(e) => {
          if (!wrapRef.current?.contains(e.relatedTarget as Node)) setOpen(false);
        }}
      >
        ?
      </button>
      {open ? (
        <span
          id={tipId}
          role="tooltip"
          className="absolute left-1/2 top-full z-40 mt-2 w-64 max-w-[80vw] -translate-x-1/2 rounded-xl border border-stroke bg-popover p-3 text-left text-sm font-normal normal-case text-foreground shadow-xl"
        >
          <span className="block font-medium">{label}</span>
          <span className="mt-1 block text-muted">{text}</span>
          {topic ? (
            <button
              type="button"
              className="mt-2 min-h-11 text-sm font-medium text-foreground underline underline-offset-2"
              onClick={() => { setOpen(false); openHelp(topic); }}
            >
              More help →
            </button>
          ) : null}
        </span>
      ) : null}
    </span>
  );
}

/** Wave 23: "Get help" button for empty/error states (server-safe to
 *  import from server components; opens Help Center on a topic). */
export function HelpButton({ topic, label = "Get help" }: { topic?: string; label?: string }) {
  return (
    <button
      type="button"
      className="action min-h-11"
      aria-keyshortcuts="?"
      onClick={() => openHelp(topic)}
    >
      {label}
    </button>
  );
}
