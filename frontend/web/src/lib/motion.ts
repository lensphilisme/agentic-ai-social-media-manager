/**
 * Wave 40 reduced-motion helpers. The globals.css
 * `@media (prefers-reduced-motion: reduce)` block neutralises CSS
 * animation/transition/scroll-behavior, but it cannot override an
 * explicit JS `scrollIntoView({ behavior: "smooth" })` — the option
 * wins over the stylesheet. Every programmatic scroll must ask here
 * so keyboard triage (j/k), wizard errors and tab bars jump instantly
 * for users who asked the OS for reduced motion.
 */
export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/** "smooth" normally, instant ("auto") under reduced motion. */
export function scrollBehavior(): ScrollBehavior {
  return prefersReducedMotion() ? "auto" : "smooth";
}

/** scrollIntoView with the reduced-motion-safe behavior filled in. */
export function scrollIntoViewSafe(
  element: Element | null | undefined,
  options: ScrollIntoViewOptions = {},
): void {
  element?.scrollIntoView({ ...options, behavior: scrollBehavior() });
}
