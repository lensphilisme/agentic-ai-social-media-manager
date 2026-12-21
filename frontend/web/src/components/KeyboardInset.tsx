"use client";

/**
 * Wave 26 keyboard avoidance. The software keyboard shrinks the visual
 * viewport but not the layout viewport, so fixed/sticky bottom chrome
 * (mobile nav, sticky save/publish bars) ends up floating above the
 * keyboard or hidden behind it, and the focused field can sit under
 * both. This watcher publishes the keyboard height as --keyboard-inset
 * plus html[data-keyboard-open]; mobile.css consumes both (nav slides
 * away, sheets and sticky bars ride above the keyboard).
 *
 * No-ops where visualViewport is unavailable. Renders nothing.
 */
import { useEffect } from "react";

export function KeyboardInset() {
  useEffect(() => {
    const viewport = window.visualViewport;
    if (!viewport) return;
    const root = document.documentElement;
    let frame = 0;

    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        // Layout height minus visible height minus the part already
        // scrolled away = the strip the keyboard occupies. Small
        // values are browser chrome collapsing, not a keyboard.
        const inset = Math.max(
          0,
          Math.round(window.innerHeight - viewport.height - viewport.offsetTop),
        );
        const open = inset > 80;
        root.style.setProperty("--keyboard-inset", open ? `${inset}px` : "0px");
        if (open) root.dataset.keyboardOpen = "true";
        else delete root.dataset.keyboardOpen;
      });
    };

    viewport.addEventListener("resize", update);
    viewport.addEventListener("scroll", update);
    update();
    return () => {
      cancelAnimationFrame(frame);
      viewport.removeEventListener("resize", update);
      viewport.removeEventListener("scroll", update);
      root.style.removeProperty("--keyboard-inset");
      delete root.dataset.keyboardOpen;
    };
  }, []);

  return null;
}
