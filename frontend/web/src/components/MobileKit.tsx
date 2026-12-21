"use client";

/**
 * Wave 26 mobile kit: bottom sheet, swipe-to-reveal row, sticky action
 * bar, and a drag-down-to-dismiss hook for existing dialogs.
 *
 * Safety rules baked in:
 * - Swipe NEVER commits an action. It only reveals a tray; the user
 *   taps the revealed button to commit. Nothing destructive or
 *   publishing can happen from a stray thumb slide.
 * - Every gesture has a non-gesture equivalent: sheets keep their
 *   Close button + Esc + backdrop tap; swipe rows keep their inline
 *   buttons (the tray is a shortcut, not the only path).
 * - Pointer events only (mouse works too, for testing), vertical
 *   scroll is never hijacked: a mostly-vertical move cancels the swipe.
 */

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
  type RefObject,
} from "react";

/* ------------------------------------------------------------------ */
/* Drag-down-to-dismiss for a dialog bottom sheet.                   */
/* Attach the returned handlers to the sheet's .sheet-handle element.  */
/* Dragging past 90px (or a fast flick) closes; otherwise it springs   */
/* back. Only the handle starts the drag, so scrolling sheet content   */
/* never fights the gesture.                                           */
/* ------------------------------------------------------------------ */
export function useSheetDrag(
  dialogRef: RefObject<HTMLDialogElement | null>,
  onClose: () => void,
) {
  const start = useRef<{ y: number; t: number } | null>(null);

  const reset = useCallback(() => {
    const el = dialogRef.current;
    if (el) {
      el.style.transform = "";
      el.style.transition = "";
    }
    start.current = null;
  }, [dialogRef]);

  return {
    onPointerDown(event: ReactPointerEvent) {
      start.current = { y: event.clientY, t: performance.now() };
      // Capture keeps move/up flowing to the handle if the thumb
      // slides off it; some browsers throw for inactive pointers.
      try {
        (event.target as HTMLElement).setPointerCapture?.(event.pointerId);
      } catch {
        /* drag still works without capture */
      }
    },
    onPointerMove(event: ReactPointerEvent) {
      if (!start.current) return;
      const dy = Math.max(0, event.clientY - start.current.y);
      const el = dialogRef.current;
      if (el) {
        el.style.transition = "none";
        el.style.transform = `translateY(${dy}px)`;
      }
    },
    onPointerUp(event: ReactPointerEvent) {
      if (!start.current) return;
      const dy = event.clientY - start.current.y;
      const dt = Math.max(1, performance.now() - start.current.t);
      const flick = dy > 40 && dy / dt > 0.5;
      reset();
      if (dy > 90 || flick) onClose();
    },
    onPointerCancel: reset,
  };
}

/* ------------------------------------------------------------------ */
/* BottomSheet: a dialog that is a centred modal on desktop and a    */
/* thumb-reach bottom sheet on mobile (mobile.css), with grab handle,  */
/* drag-down dismiss, backdrop tap, Esc, and focus return.             */
/* ------------------------------------------------------------------ */
export function BottomSheet({
  open,
  onClose,
  label,
  children,
}: {
  open: boolean;
  onClose: () => void;
  label: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const drag = useSheetDrag(ref, onClose);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-label={label}
      className="mobile-drawer"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClick={(event) => {
        if (event.target === ref.current) onClose();
      }}
    >
      <div className="sheet-handle" aria-hidden="true" {...drag} />
      {children}
    </dialog>
  );
}

/* ------------------------------------------------------------------ */
/* SwipeActions: swipe left to reveal one action tray button.          */
/* `actionLabel` is what the tray button says; tapping it (and only    */
/* tapping it) runs onAction. A visible hint is left to the caller —  */
/* rows using this keep their normal inline buttons too.               */
/* ------------------------------------------------------------------ */
const TRAY_WIDTH = 96;

export function SwipeActions({
  actionLabel,
  onAction,
  disabled = false,
  children,
}: {
  actionLabel: string;
  onAction: () => void;
  disabled?: boolean;
  children: ReactNode;
}) {
  const [offset, setOffset] = useState(0);
  const [swiping, setSwiping] = useState(false);
  const start = useRef<{ x: number; y: number; base: number } | null>(null);
  const cancelled = useRef(false);

  function down(event: ReactPointerEvent) {
    if (disabled || event.pointerType === "mouse") return;
    start.current = { x: event.clientX, y: event.clientY, base: offset };
    cancelled.current = false;
  }
  function move(event: ReactPointerEvent) {
    if (!start.current || cancelled.current) return;
    const dx = event.clientX - start.current.x;
    const dy = event.clientY - start.current.y;
    // Mostly-vertical = the user is scrolling the page. Hands off.
    if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx)) {
      cancelled.current = true;
      setSwiping(false);
      setOffset(start.current.base);
      return;
    }
    if (Math.abs(dx) > 8) setSwiping(true);
    const next = Math.min(0, Math.max(-TRAY_WIDTH, start.current.base + dx));
    setOffset(next);
  }
  function up() {
    if (!start.current) return;
    start.current = null;
    setSwiping(false);
    // Snap open past 40% of the tray, closed otherwise. Reveal only —
    // committing still requires tapping the tray button.
    setOffset((current) => (current < -TRAY_WIDTH * 0.4 ? -TRAY_WIDTH : 0));
  }

  return (
    <div className="swipe-row">
      <div className="swipe-row-tray" aria-hidden={offset === 0}>
        <button
          type="button"
          className="action action-primary"
          tabIndex={offset === 0 ? -1 : 0}
          disabled={disabled}
          onClick={() => {
            setOffset(0);
            onAction();
          }}
        >
          {actionLabel}
        </button>
      </div>
      <div
        className="swipe-row-body"
        data-swiping={swiping}
        style={{ transform: `translateX(${offset}px)` }}
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
      >
        {children}
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* StickyActionBar: keeps Save/Publish/Next in thumb reach at the      */
/* bottom of a long mobile form. Plain div on desktop (the sticky     */
/* styling lives in mobile.css under <=767px).                          */
/* ------------------------------------------------------------------ */
export function StickyActionBar({
  label,
  children,
  className = "",
}: {
  label: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={`sticky-action-bar ${className}`}>
      {children}
    </div>
  );
}
