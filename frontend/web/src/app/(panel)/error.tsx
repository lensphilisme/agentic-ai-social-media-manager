"use client";

import { useEffect, useState } from "react";
import { ErrorRetry } from "@/components/Skeleton";

/**
 * Panel error boundary (Wave 21): distinguishes offline from a server
 * failure, offers an in-place retry (reset re-renders the route
 * without a full reload), and auto-retries once when the connection
 * comes back after an offline failure.
 */
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  const [offline, setOffline] = useState(
    () => typeof navigator !== "undefined" && navigator.onLine === false,
  );

  useEffect(() => {
    const goOffline = () => setOffline(true);
    const goOnline = () => {
      setOffline(false);
      reset();
    };
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, [reset]);

  return (
    <section className="space-y-4">
      <h1 className="text-xl font-semibold">This page could not be loaded</h1>
      <ErrorRetry
        message={
          offline
            ? "You are offline. This page will retry by itself when the connection returns."
            : "Something went wrong loading this page. Your data is not lost — try again."
        }
        onRetry={reset}
      />
    </section>
  );
}
