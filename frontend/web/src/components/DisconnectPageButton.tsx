"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { apiDeleteJson } from "@/lib/api";

/** Disconnect a Page: confirm first, then DELETE (token deleted server-side,
 * agents paused, queued posts cancelled). Theme tokens only, 44px target. */
export function DisconnectPageButton({ pageId, pageName }: { pageId: number; pageName: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  async function disconnect() {
    if (!window.confirm(
      `Disconnect ${pageName}? Its stored access token will be deleted, agents feeding it will pause, and queued or scheduled posts for it will be cancelled.`,
    )) return;
    setBusy(true);
    setError("");
    try {
      await apiDeleteJson(`/pages/${pageId}`);
      setDone(true);
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not disconnect this Page");
    } finally {
      setBusy(false);
    }
  }

  if (done) return <p className="mt-3 text-sm text-muted" role="status">Disconnected — token deleted.</p>;
  return (
    <div className="mt-3">
      <button
        type="button"
        className="action min-h-11"
        disabled={busy}
        onClick={() => void disconnect()}
      >
        {busy ? "Disconnecting…" : "Disconnect"}
      </button>
      {error ? <p className="mt-2 text-sm text-danger" role="alert">{error}</p> : null}
    </div>
  );
}
