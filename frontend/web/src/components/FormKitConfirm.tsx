"use client";

// Wave 96: ConfirmDialog/useConfirm split out of FormKit.tsx (same
// whole-module sync-byte reason as the Wave 90 FormKitToast split):
// routes that import FormKit for drafts/selects/tables but never
// confirm (topics, agents/new) were carrying the dialog code.
import { useCallback, useEffect, useId, useRef, useState } from "react";

/** Focus fallback when the invoking control unmounted (wave 79). */
const mainEl = () => document.getElementById("main-content");

/* ---------------- accessible confirm (window.confirm replacement) ---------------- */
export function ConfirmDialog({
  open, title, body, confirmLabel = "Confirm", danger = false, onConfirm, onCancel,
}: {
  open: boolean; title: string; body?: string; confirmLabel?: string;
  danger?: boolean; onConfirm: () => void; onCancel: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const confirmRef = useRef<HTMLButtonElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const returnFocus = useRef<Element | null>(null);
  const titleId = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      returnFocus.current = document.activeElement;
      dialog.showModal();
      // showModal() focuses the first focusable child (Cancel), which
      // would make Enter cancel while the button promises Enter confirms.
      // Focus Confirm explicitly — except for danger dialogs, where
      // Cancel keeps focus so a stray Enter cannot destroy anything.
      (danger ? cancelRef : confirmRef).current?.focus();
    } else if (!open && dialog.open) {
      dialog.close();
      // Wave 79: the invoker may have unmounted while the dialog was
      // open (confirming a delete removes its row); focusing a
      // detached node drops focus to <body>. Fall back to <main>.
      const target = returnFocus.current as HTMLElement | null;
      (target?.isConnected ? target
        : mainEl())?.focus({ preventScroll: true });
    }
  }, [open, danger]);
  // Always mounted: unmounting when open flips false removed the
  // dialog before the effect could close() it and return focus,
  // dropping keyboard users on <body> (wave 40 Playwright).
  return (
    <dialog ref={ref} aria-labelledby={titleId} onCancel={(e) => { e.preventDefault(); onCancel(); }}
      onClick={(e) => { if (e.target === ref.current) onCancel(); }}
      className="w-[calc(100%-2rem)] max-w-md rounded-2xl border border-stroke bg-popover p-0 text-foreground backdrop:bg-[var(--overlay)]">
      <div className="space-y-3 p-5">
        <h2 id={titleId} className="text-base font-semibold">{title}</h2>
        {body ? <p className="text-sm text-muted">{body}</p> : null}
        <div className="flex flex-col-reverse gap-2 pt-1 sm:flex-row sm:justify-end">
          <button type="button" ref={cancelRef} onClick={onCancel} className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm hover:bg-surface-2">Cancel <span className="text-muted">(Esc)</span></button>
          <button type="button" ref={confirmRef} onClick={onConfirm}
            className={danger
              ? "min-h-11 rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_14%,transparent)] px-4 py-2 text-sm font-semibold text-danger hover:bg-[color-mix(in_srgb,var(--danger)_14%,transparent)]"
              : "min-h-11 rounded-xl border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] px-4 py-2 text-sm font-semibold text-success hover:bg-[color-mix(in_srgb,var(--success)_15%,transparent)]"}>
            {confirmLabel}{danger ? null : <span className="opacity-70"> (Enter)</span>}
          </button>
        </div>
      </div>
    </dialog>
  );
}

export type ConfirmRequest = {
  title: string; body?: string; confirmLabel?: string; danger?: boolean;
  onConfirm: () => void;
};
/** One-line ConfirmDialog adoption: const { ask, confirmElement } = useConfirm();
 *  ask({ title, body, confirmLabel, danger, onConfirm }); render {confirmElement}. */
export function useConfirm() {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  const [open, setOpen] = useState(false);
  const ask = useCallback((next: ConfirmRequest) => { setRequest(next); setOpen(true); }, []);
  // Keep the last request mounted with open=false so ConfirmDialog's
  // effect can close the native dialog and return focus to the
  // invoker; unmounting here dropped focus to <body>.
  const confirmElement = request ? (
    <ConfirmDialog open={open} title={request.title} body={request.body}
      confirmLabel={request.confirmLabel} danger={request.danger}
      onCancel={() => setOpen(false)}
      onConfirm={() => { const fn = request.onConfirm; setOpen(false); fn(); }} />
  ) : null;
  return { ask, confirmElement };
}

