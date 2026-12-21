import { PageSkeleton } from "@/components/Skeleton";

/** Wave 21: shared skeleton shape (per-route files override label). */
export default function Loading() {
  return <PageSkeleton label="Loading your workspace…" />;
}
