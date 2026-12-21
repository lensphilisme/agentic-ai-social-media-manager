"use client";

import { useRef, useState } from "react";
import { apiPostJson } from "@/lib/api";

type RetryResult = {
  ok: boolean;
  post_id: number;
  instagram_status: string;
  instagram_media_id?: string | null;
  error?: string | null;
};

/**
 * "Retry Instagram" for a published post whose Instagram cross-post
 * failed. Re-runs only the Instagram half server-side (Facebook is
 * never re-sent); the result is reported through onResult so the host
 * view can toast it and refresh its rows.
 */
export function InstagramRetryButton({
  postId,
  onResult,
}: {
  postId: number;
  onResult: (message: string, ok: boolean) => void;
}) {
  const [busy, setBusy] = useState(false);
  const running = useRef(false);

  async function retry() {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    try {
      const result = await apiPostJson<RetryResult>(
        "/posts/" + postId + "/retry-instagram",
        {},
      );
      onResult(
        result.ok
          ? `Post #${postId} is now on Instagram too. Facebook was not re-sent.`
          : `Instagram retry for post #${postId} failed again: ${result.error || "Instagram could not accept the post."} Facebook is still live.`,
        result.ok,
      );
    } catch (cause) {
      onResult(
        cause instanceof Error
          ? cause.message
          : `Instagram retry for post #${postId} could not be started.`,
        false,
      );
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      className="action min-h-11"
      disabled={busy}
      aria-label={`Retry Instagram cross-post for post ${postId}`}
      onClick={(event) => {
        event.stopPropagation();
        void retry();
      }}
    >
      {busy ? "Retrying Instagram…" : "Retry Instagram"}
    </button>
  );
}

export function InstagramFailedBadge() {
  return (
    <span className="status-pill border-[color-mix(in_srgb,var(--warning)_50%,transparent)] bg-[color-mix(in_srgb,var(--warning)_10%,transparent)] text-warning">
      Instagram failed
    </span>
  );
}
