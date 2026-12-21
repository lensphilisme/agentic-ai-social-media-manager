"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { HelpCenter } from "./HelpCenter";
import { openHelp } from "@/lib/help-content";
import { useRouter } from "next/navigation";

export { SHORTCUTS } from "@/lib/shortcuts";
import { SHORTCUTS } from "@/lib/shortcuts";

function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/**
 * Keyboard shortcuts for the panel: `g` then a letter navigates, `?`
 * opens the Help Center (Wave 23: searchable help + shortcut table,
 * replacing the shortcuts-only dialog), `/` opens search. Shortcuts
 * never fire while typing, and never with Ctrl/Cmd/Alt held.
 *
 * Discoverability: `?` was invisible, so a one-time hint chip shows
 * until dismissed (localStorage), then never again. Wave 100: the
 * chip body is pointer-events-none (only its buttons take clicks)
 * and it auto-hides after 20s without marking itself seen — it sat
 * bottom-right over wizard Next/Skip indefinitely and swallowed
 * the click (wave 97 residual).
 */
const HINT_KEY = "agentic:help-hint-seen";

export function KeyboardShortcuts() {
  const router = useRouter();
  const [showHint, setShowHint] = useState(() => {
    try {
      // Wave 27: keyboard hint only where a keyboard is plausible.
      // On touch phones the fixed chip sat over thumb-reach actions
      // (it blocked "Reopen as draft" in the seeded journey) while
      // advertising keys the device does not have.
      return typeof window !== "undefined"
        && window.matchMedia("(hover: hover) and (pointer: fine)").matches
        && !window.localStorage.getItem(HINT_KEY);
    } catch { return false; /* private mode: skip the hint */ }
  });
  const pendingG = useRef(0);

  // Wave 100: auto-hide (not dismiss) after 20s; a later visit can
  // still show it until the user actually dismisses/opens help.
  useEffect(() => {
    if (!showHint) return;
    const timer = window.setTimeout(() => setShowHint(false), 20000);
    return () => window.clearTimeout(timer);
  }, [showHint]);

  function dismissHint() {
    setShowHint(false);
    try { window.localStorage.setItem(HINT_KEY, "1"); } catch { /* ignore */ }
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.defaultPrevented || event.isComposing) return;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (isTypingTarget(event.target)) return;
      // Wave 40: g+letter / ? / / used to fire while a modal dialog
      // was open (focus on a dialog button is not a typing target),
      // navigating away from under the modal. Comments/PostWorkspace
      // triage already guards this way; match it.
      if (document.querySelector("dialog[open]")) return;
      const key = event.key.toLowerCase();
      if (key === "/" && !event.shiftKey) {
        event.preventDefault();
        window.dispatchEvent(new Event("agentic:open-search"));
        return;
      }
      if (key === "?" || (event.key === "/" && event.shiftKey)) {
        event.preventDefault();
        dismissHint();
        openHelp();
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
          router.push(match.href);
        }
        return;
      }
      if (key === "g" && !event.shiftKey) {
        pendingG.current = now;
        return;
      }
      // Wave 53: single-key create. `n` is unused by the Comments /
      // PostWorkspace triage keys (j k a i s x Shift+A) and the typing
      // + dialog guards above already ran.
      if (key === "n" && !event.shiftKey) {
        event.preventDefault();
        router.push("/studio?tab=manual");
      }
    }
    window.addEventListener("keydown", onKeyDown);
    // Wave 56 handoff: tell DeferredChrome's early handler to stand
    // down, and open help if `?` was pressed before this chunk loaded.
    const w = window as unknown as { __agenticOpenHelp?: boolean };
    const clearPending = () => { w.__agenticOpenHelp = false; };
    window.addEventListener("agentic:open-help", clearPending);
    window.dispatchEvent(new Event("agentic:shortcuts-live"));
    if (w.__agenticOpenHelp) { w.__agenticOpenHelp = false; window.setTimeout(() => { dismissHint(); openHelp(); }, 0); }
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("agentic:open-help", clearPending);
    };
  }, [router]);

  return (
    <>
      <HelpCenter shortcuts={SHORTCUTS} />
      {showHint ? createPortal(
        // Wave 100: portal to body — mounted in the sticky header
        // (DeferredChrome) whose mobile backdrop-blur is a containing
        // block for position:fixed, so at 390 the hint rendered
        // offscreen above the viewport (same trap SessionExpired
        // already portals around).
        <div
          role="status"
          className="pointer-events-none fixed bottom-[calc(var(--mobile-nav-h,0px)+env(safe-area-inset-bottom,0px)+1rem)] right-4 z-40 flex max-w-[calc(100vw-2rem)] flex-wrap items-center gap-2 rounded-2xl border border-stroke bg-popover px-3 py-2 text-sm shadow-xl md:bottom-4 [&_button]:pointer-events-auto"
        >
          <span>
            Press <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">n</kbd> to create a post, <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">?</kbd> for
            help, <kbd className="rounded border border-stroke-2 bg-inset-2 px-1.5 py-0.5 font-mono text-xs">Ctrl K</kbd> to search.
          </span>
          <button
            type="button"
            className="action min-h-11"
            aria-keyshortcuts="?"
            onClick={() => { dismissHint(); openHelp(); }}
          >
            Open help
          </button>
          <button type="button" className="action min-h-11" aria-label="Dismiss help hint" onClick={dismissHint}>
            ✕
          </button>
        </div>,
        document.body,
      ) : null}
    </>
  );
}
