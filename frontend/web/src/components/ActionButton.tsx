"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiPostJson } from "@/lib/api";
import { localizedNavigation, t } from "@/lib/i18n";
import { useLocale } from "./useLocale";
import { td } from "@/lib/i18n-deep";

export function ActionButton({
  label,
  deepKey,
  endpoint,
  body,
  disabled = false,
  disabledReason,
}: {
  label: string;
  /** Wave 80: deep-i18n key for the label (English stays in label). */
  deepKey?: string;
  endpoint: string;
  body?: unknown;
  disabled?: boolean;
  disabledReason?: string;
}) {
  const [locale] = useLocale();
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
      setMessage(result?.mode === "eager" ? t(locale, "actionCompleted") : t(locale, "actionStarted"));
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : t(locale, "actionFailed"));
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
        aria-busy={busy || undefined}
        title={disabled ? disabledReason : undefined}
      >
        {busy ? <span aria-hidden="true" className="ds-spinner" /> : null}
        {busy ? t(locale, "submitting") : deepKey ? td(locale, deepKey, label) : label}
      </button>
      {disabled && disabledReason ? <p className="max-w-xs text-xs leading-relaxed text-muted">{disabledReason}</p> : null}
      {message ? (
        <p role="status" className="max-w-xs text-xs leading-relaxed text-success">
          {message} <Link href="/activity" className="underline">{localizedNavigation(locale).find((n) => n.href === "/activity")?.label ?? "Activity"}</Link>
        </p>
      ) : null}
      {error ? <p role="alert" className="max-w-xs break-words text-xs leading-relaxed text-danger">{error}</p> : null}
    </div>
  );
}
