"use client";

import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";

/** Wave 80: inbox loads as an async chunk (ssr:false) so its
 *  deep-i18n strings stay out of the comments route's
 *  synchronous JS budget. It fetches client-side, so SSR only
 *  ever painted the skeleton. */
export const CommentsClient = dynamic(
  () => import("./CommentsClient").then((m) => m.CommentsClient),
  { ssr: false, loading: () => <ListSkeleton label="Loading comments…" rows={4} /> },
);
