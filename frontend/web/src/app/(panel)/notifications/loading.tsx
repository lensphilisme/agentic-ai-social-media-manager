import { PageSkeleton } from "@/components/Skeleton";

/** Wave 21: route-shaped skeleton so navigation paints instantly. */
export default function Loading() {
  return <PageSkeleton label="Loading notifications…" />;
}
