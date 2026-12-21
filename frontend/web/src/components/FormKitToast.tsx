"use client";

// Wave 90 — split from FormKit.tsx: toasts + date-range presets.
// Every importer is a cold route/component; keeping these out of
// FormKit core stops them riding in the synchronous JS of routes
// that only need autosave/SearchableSelect/useConfirm (agents/new
// headroom). ToastStack's aria-live region still mounts with the
// page (static import at call sites, not lazy) — wave 79 intact.
import { useCallback, useEffect, useRef, useState } from "react";
import { dateRangePresets } from "@/lib/form-utils";

/** Focus fallback when the invoking control unmounted (wave 79). */
const mainEl = () => document.getElementById("main-content");

const presetChip = (active: boolean) =>
  `min-h-11 rounded-full border px-3 py-1 text-xs ${active ? "border-stroke-2 bg-surface-2 font-semibold text-foreground" : "border-stroke bg-surface text-foreground/75 hover:bg-surface-2"}`;

export type Toast = {
  id: number; message: string; actionLabel?: string;
  onAction?: () => void; onExpire?: () => void;
};
export function useToasts(timeoutMs = 8000) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const timers = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());
  const paused = useRef<Set<number>>(new Set());
  const nextId = useRef(1);
  // Wave 100: listRef mirrors state so expiry side effects run
  // outside a state updater (updaters must be pure; StrictMode
  // double-invokes them, which would double-commit an Undo delete).
  const listRef = useRef<Toast[]>([]);
  const dismiss = useCallback((id: number, runExpire: boolean) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
    paused.current.delete(id);
    const toast = listRef.current.find((t) => t.id === id);
    listRef.current = listRef.current.filter((t) => t.id !== id);
    setToasts(listRef.current);
    if (toast && runExpire) toast.onExpire?.();
  }, []);
  const push = useCallback((toast: Omit<Toast, "id">) => {
    const id = nextId.current++;
    // Wave 100: the stacking cap evicted the oldest toast silently —
    // an Undo toast pushed out by newer ones never ran onExpire, so
    // its delete never committed. Eviction now expires it for real.
    for (const evicted of listRef.current.slice(0, Math.max(0, listRef.current.length - 3))) {
      dismiss(evicted.id, true);
    }
    listRef.current = [...listRef.current, { ...toast, id }];
    setToasts(listRef.current);
    timers.current.set(id, setTimeout(() => dismiss(id, true), timeoutMs));
    return id;
  }, [dismiss, timeoutMs]);
  // Wave 40: an Undo toast expiring under the user's cursor/focus
  // commits the delete they were about to undo (WCAG 2.2.1 timing).
  // Hovering or tabbing into the toast pauses its clock; leaving
  // restarts a full window.
  const pause = useCallback((id: number) => {
    if (paused.current.has(id)) return;
    paused.current.add(id);
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
  }, []);
  const resume = useCallback((id: number) => {
    if (!paused.current.delete(id)) return;
    timers.current.set(id, setTimeout(() => dismiss(id, true), timeoutMs));
  }, [dismiss, timeoutMs]);
  /** Optimistic delete: caller removes rows now; commit runs on expiry,
   *  Undo restores and cancels the commit. No confirm dialog needed. */
  const undoable = useCallback((message: string, commit: () => void, undo: () => void) => {
    push({ message, actionLabel: "Undo", onAction: undo, onExpire: commit });
  }, [push]);
  useEffect(() => () => { timers.current.forEach((t) => clearTimeout(t)); }, []);
  return { toasts, push, undoable, dismiss, pause, resume };
}

export function ToastStack({ toasts, dismiss, pause, resume }: {
  toasts: Toast[];
  dismiss: (id: number, runExpire: boolean) => void;
  pause?: (id: number) => void;
  resume?: (id: number) => void;
}) {
  // Wave 79: the live region must exist BEFORE the first toast or
  // screen readers commonly miss the announcement (region and
  // content inserted together) — always render the (empty) stack.
  // Keyboard dismiss/undo unmounts the focused button and drops
  // focus to <body>; settle it on the next toast control, else
  // <main>. Keyboard activation only (detail 0).
  // Wave 100: the stack body is pointer-events-none — bottom-right
  // (full-width bottom on phones) it covered Next/Skip/Publish and
  // swallowed clicks for its whole 8s. Only Undo/✕ take clicks;
  // hover/focus on those still pauses expiry (wave 40).
  return (
    <div aria-live="polite" onClick={(e) => {
      const stack = e.currentTarget;
      if (!e.detail) setTimeout(() => (stack.querySelector("button")
        ?? mainEl())?.focus({ preventScroll: true }));
    }} className="pointer-events-none fixed inset-x-3 bottom-24 z-50 flex flex-col items-center gap-2 sm:inset-x-auto sm:right-5 sm:bottom-5 sm:items-end [&_button]:pointer-events-auto">
      {toasts.map((toast) => (
        <div key={toast.id} role="status"
          onMouseEnter={() => pause?.(toast.id)} onMouseLeave={() => resume?.(toast.id)}
          onFocus={() => pause?.(toast.id)}
          onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) resume?.(toast.id); }}
          className="toast-in flex w-full max-w-md items-center gap-3 rounded-xl border border-stroke bg-toast px-4 py-3 text-sm text-foreground shadow-lg">
          <span className="min-w-0 flex-1 break-words">{toast.message}</span>
          {toast.actionLabel && toast.onAction ? (
            <button type="button" onClick={() => { toast.onAction?.(); dismiss(toast.id, false); }}
              className="min-h-11 shrink-0 rounded-lg border border-stroke bg-surface px-3 py-1 font-semibold text-foreground hover:bg-surface-2">
              {toast.actionLabel}
            </button>
          ) : null}
          <button type="button" aria-label="Dismiss notification" onClick={() => dismiss(toast.id, true)}
            className="min-h-11 min-w-11 shrink-0 rounded-lg border border-stroke bg-surface px-2 text-foreground/75 hover:bg-surface-2">✕</button>
        </div>
      ))}
    </div>
  );
}

export function DateRangePresets({ from, through, onPick }: {
  from: string; through: string; onPick: (from: string, through: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label="Date range shortcuts">
      {dateRangePresets().map((preset) => {
        const active = preset.from === from && preset.through === through;
        return (
          <button key={preset.id} type="button" aria-pressed={active}
            onClick={() => onPick(preset.from, preset.through)}
            className={presetChip(active)}>
            {preset.label}
          </button>
        );
      })}
    </div>
  );
}
