"use client";

import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";

/** Wave 80: calendar + queue workspace load as async chunks
 *  (ssr:false) so their deep-i18n strings stay out of the
 *  scheduler route's synchronous JS budget. Both fetch their
 *  data client-side, so SSR only ever painted the skeleton. */
export const ContentCalendar = dynamic(
  () => import("@/components/ContentCalendar").then((m) => m.ContentCalendar),
  { ssr: false, loading: () => <ListSkeleton label="Loading calendar…" rows={4} /> },
);
export const PostWorkspace = dynamic(
  () => import("@/components/PostWorkspace").then((m) => m.PostWorkspace),
  { ssr: false, loading: () => <ListSkeleton label="Loading scheduled posts…" rows={3} /> },
);
