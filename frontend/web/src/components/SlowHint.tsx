/**
 * Wave 58: visible waking-up hint inside route skeletons. Server
 * navigations have no client request for lib/api.ts to signal on, so
 * the skeleton itself escalates after 6s: say why (the free backend
 * sleeps when idle and takes ~40s to wake) instead of pulsing
 * silently until the user assumes it hung and reloads — which
 * restarts the wait.
 *
 * Pure CSS reveal (.slow-hint in globals.css), deliberately not a
 * client timer: a Suspense fallback does not hydrate until the
 * stream completes, so a useEffect timer never fires during the
 * exact cold load this exists for (proven in the Wave 58 harness).
 */
export function SlowHint() {
  return (
    <div className="slow-hint" data-slow-hint="">
      <p className="overflow-hidden rounded-2xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-4 py-3 text-sm leading-relaxed text-warning">
        Still loading — the server may be waking up after sleeping (free
        hosting does this when idle). The first load can take up to a
        minute; keep this page open and it will appear by itself.
      </p>
    </div>
  );
}
