"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiPostJson } from "@/lib/api";

export function ActionButton({
  label,
  endpoint,
  body,
  disabled = false,
  disabledReason,
}: {
  label: string;
  endpoint: string;
  body?: unknown;
  disabled?: boolean;
  disabledReason?: string;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const router = useRouter();
  async function run() {
    setBusy(true);
    setMessage("");
    setError("");
    try {
      const result = await apiPostJson<{ task_id?: string; job_id?: string; mode?: string }>(endpoint, body ?? {});
      setMessage(result?.mode === "eager" ? "Completed. Dashboard refreshed." : "Started. Check Activity for progress.");
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "That could not be started. Try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-2">
      <button
        className="action"
        onClick={() => void run()}
        disabled={busy || disabled}
        title={disabled ? disabledReason : undefined}
      >
        {busy ? "Submitting…" : label}
      </button>
      {disabled && disabledReason ? <p className="max-w-xs text-xs text-muted">{disabledReason}</p> : null}
      {message ? (
        <p role="status" className="max-w-xs text-xs text-success">
          {message} <Link href="/activity" className="underline">Activity</Link>
        </p>
      ) : null}
      {error ? <p role="alert" className="max-w-xs break-words text-xs text-danger">{error}</p> : null}
    </div>
  );
}
