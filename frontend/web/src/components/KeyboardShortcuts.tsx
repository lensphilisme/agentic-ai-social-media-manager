"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";

/** g + key navigation (press g, then the key). */
export const SHORTCUTS: { keys: string; label: string; href: string }[] = [
  { keys: "g d", label: "Dashboard", href: "/dashboard" },
  { keys: "g a", label: "Agents", href: "/agents" },
  { keys: "g h", label: "Agent health", href: "/agents/health" },
  { keys: "g f", label: "Influencers", href: "/influencers" },
  { keys: "g t", label: "Templates", href: "/templates" },
  { keys: "g p", label: "Pages", href: "/pages" },
  { keys: "g o", label: "Topics", href: "/topics" },
  { keys: "g s", label: "Studio", href: "/studio" },
  { keys: "g v", label: "Inspiration (viral bank)", href: "/inspiration" },
  { keys: "g m", label: "Comments", href: "/comments" },
  { keys: "g l", label: "Scheduler", href: "/scheduler" },
  { keys: "g y", label: "Activity", href: "/activity" },
  { keys: "g r", label: "Analytics", href: "/analytics" },
  { keys: "g e", label: "Engagement", href: "/engagement" },
  { keys: "g b", label: "Browser", href: "/browser" },
  { keys: "g u", label: "Account", href: "/account" },
];

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/**
 * Keyboard shortcuts for the panel: `g` then a letter navigates, `?`
 * opens the help modal, `Esc` closes it. Shortcuts never fire while
 * typing in an input, textarea, select, or editable region, and never
 * with Ctrl/Cmd/Alt held (browser shortcuts keep working).
 */
export function KeyboardShortcuts() {
  const router = useRouter();
  const [helpOpen, setHelpOpen] = useState(false);
  const pendingG = useRef(0);
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (isTypingTarget(event.target)) return;
      const key = event.key.toLowerCase();
      if (key === "?" || (event.key === "/" && event.shiftKey)) {
        event.preventDefault();
        setHelpOpen(true);
        return;
      }
      if (key === "escape") {
        pendingG.current = 0;
        return;
      }
      const now = Date.now();
      if (pendingG.current && now - pendingG.current <= 1000) {
        pendingG.current = 0;
        const match = SHORTCUTS.find((s) => s.keys === `g ${key}`);
        if (match) {
          event.preventDefault();
          setHelpOpen(false);
          router.push(match.href);
        }
        return;
      }
      if (key === "g" && !event.shiftKey) {
        pendingG.current = now;
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [router]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (helpOpen && !dialog.open) dialog.showModal();
    if (!helpOpen && dialog.open) dialog.close();
  }, [helpOpen]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="keyboard-shortcuts-title"
      className="w-[min(92vw,34rem)] rounded-2xl border border-stroke bg-popover p-0 text-foreground shadow-2xl backdrop:bg-black/60"
      onClose={() => setHelpOpen(false)}
      onClick={(e) => { if (e.target === dialogRef.current) setHelpOpen(false); }}
    >
      <div className="max-h-[85dvh] overflow-y-auto p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="keyboard-shortcuts-title" className="text-lg font-semibold">Keyboard shortcuts</h2>
            <p className="mt-1 text-sm text-muted">
              Press <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">g</kbd>,
              then a letter. Shortcuts pause while you type in a field.
            </p>
          </div>
          <button type="button" className="action min-h-11 shrink-0" onClick={() => setHelpOpen(false)}>
            Close
          </button>
        </div>
        <ul className="mt-4 grid grid-cols-1 gap-1 sm:grid-cols-2">
          {SHORTCUTS.map((s) => (
            <li key={s.keys} className="flex min-h-11 items-center justify-between gap-3 rounded-lg px-2 py-1 text-sm hover:bg-surface-2">
              <span>{s.label}</span>
              <span className="flex gap-1" aria-label={`Press ${s.keys}`}>
                {s.keys.split(" ").map((k) => (
                  <kbd key={k} className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">{k}</kbd>
                ))}
              </span>
            </li>
          ))}
          <li className="flex min-h-11 items-center justify-between gap-3 rounded-lg px-2 py-1 text-sm hover:bg-surface-2">
            <span>Search everything</span>
            <span className="flex gap-1" aria-label="Press Control or Command K">
              <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">Ctrl/⌘</kbd>
              <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">K</kbd>
            </span>
          </li>
          <li className="flex min-h-11 items-center justify-between gap-3 rounded-lg px-2 py-1 text-sm hover:bg-surface-2">
            <span>This help</span>
            <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">?</kbd>
          </li>
        </ul>
      </div>
    </dialog>
  );
}
