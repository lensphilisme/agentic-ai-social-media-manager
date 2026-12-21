/**
 * Shared loading skeletons (Wave 21). One shape language everywhere —
 * route loading.tsx files, lazy tab panels, and client lists all paint
 * the same pulsing blocks instead of a mix of "Loading…" text panels
 * that collapse/reflow when data lands. Server-safe (no hooks): usable
 * from loading.tsx and as a next/dynamic fallback.
 *
 * The visible text is a single sr-only status; the blocks are
 * aria-hidden so screen readers hear one announcement, not a grid.
 * Wave 58: each shape also carries SlowHint, which turns visible
 * after 6s to explain a cold-backend wake instead of pulsing mute.
 */
import { SlowHint } from "@/components/SlowHint";
export function SkeletonBlock({ className = "h-28" }: { className?: string }) {
  // Wave 42: hairline border so blocks keep the card edge language in
  // light mode, where surface-2 alone nearly matches the ground.
  return <div aria-hidden="true" className={`skeleton rounded-2xl border border-stroke bg-surface-2 ${className}`} />;
}

export function ListSkeleton({ label, rows = 4 }: { label: string; rows?: number }) {
  return (
    <div role="status" aria-busy="true" className="space-y-3">
      <span className="sr-only">{label}</span>
      <SlowHint />
      {Array.from({ length: rows }, (_, i) => (
        <SkeletonBlock key={i} className="h-24" />
      ))}
    </div>
  );
}

export function CardGridSkeleton({ label, cards = 6 }: { label: string; cards?: number }) {
  return (
    <div role="status" aria-busy="true" className="space-y-4">
      <span className="sr-only">{label}</span>
      <SlowHint />
      <SkeletonBlock className="h-10 w-56 max-w-full" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: cards }, (_, i) => (
          <SkeletonBlock key={i} className="h-44" />
        ))}
      </div>
    </div>
  );
}

/** Whole-route skeleton: title bar + stat row + main panel. */
export function PageSkeleton({ label }: { label: string }) {
  return (
    <div role="status" aria-busy="true" className="space-y-5">
      <span className="sr-only">{label}</span>
      <SlowHint />
      <SkeletonBlock className="h-11 w-64 max-w-full" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <SkeletonBlock key={i} className="h-28" />
        ))}
      </div>
      <SkeletonBlock className="h-64" />
    </div>
  );
}

/**
 * One error-with-retry shape (Wave 21): plain message + a real Retry
 * button, instead of dead-end red text that forces a full refresh.
 * `onRetry` may be a refetch or a route reset().
 */
export function ErrorRetry({
  message,
  onRetry,
  retryLabel = "Try again",
}: {
  message: string;
  onRetry: () => void;
  retryLabel?: string;
}) {
  return (
    <div
      role="alert"
      // Wave 42: danger token via color-mix, not hardcoded rose-300 —
      // rose-300 tints are tuned for dark and wash out on light.
      className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-4 text-sm leading-relaxed text-danger"
    >
      <p className="min-w-0 flex-1">{message}</p>
      <button type="button" className="action min-h-11 shrink-0" onClick={onRetry}>
        {retryLabel}
      </button>
    </div>
  );
}
