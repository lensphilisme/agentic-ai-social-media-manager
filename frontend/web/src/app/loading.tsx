import { PageSkeleton } from "@/components/Skeleton";

/**
 * Wave 58 root loading boundary: the panel layout itself awaits the
 * session check, so the panel's own loading.tsx cannot paint until
 * that resolves — on a cold backend the first load was a blank page
 * for the whole wake-up. This boundary sits above the panel layout,
 * so the skeleton (with its waking-up hint) paints immediately.
 * Static routes (login, legal) never suspend, so they never show it.
 */
export default function Loading() {
  return (
    <div className="grain bg-atmosphere min-h-screen px-4 py-6 md:px-8">
      <div className="mx-auto max-w-[1100px]">
        <PageSkeleton label="Loading your workspace…" />
      </div>
    </div>
  );
}
