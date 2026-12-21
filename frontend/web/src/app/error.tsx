"use client";

import { useEffect, useState } from "react";
import { ErrorRetry } from "@/components/Skeleton";

/**
 * Wave 58 root error boundary: failures in the panel layout itself
 * (e.g. the session check against a backend that never woke) used to
 * fall through to the framework's bare crash page — a dead end with
 * no retry. This catches them with the same offline-aware retry as
 * the panel boundary, plus a way back to sign-in.
 *
 * Wave 70: retry is a full reload, not reset() — proven with a
 * malformed /auth/me: reset() re-rendered the boundary without
 * refetching the failed layout, so Try again showed the same error
 * forever even after the backend healed.
 */
export default function RootError() {
  const [offline, setOffline] = useState(
    () => typeof navigator !== "undefined" && navigator.onLine === false,
  );

  useEffect(() => {
    const goOffline = () => setOffline(true);
    const goOnline = () => {
      setOffline(false);
      window.location.reload();
    };
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, []);

  return (
    <main className="grain bg-atmosphere grid min-h-screen place-items-center px-4 py-10">
      <section className="w-full max-w-lg space-y-4">
        <h1 className="text-xl font-semibold">The panel could not be loaded</h1>
        <ErrorRetry
          message={
            offline
              ? "You are offline. This page will retry by itself when the connection returns."
              : "Something went wrong reaching the server — it may still be waking up. Your data is not lost; wait a few seconds and try again."
          }
          onRetry={() => window.location.reload()}
        />
        <p className="text-sm text-muted">
          Still stuck? <a className="underline" href="/login">Go to sign-in</a>
        </p>
      </section>
    </main>
  );
}
