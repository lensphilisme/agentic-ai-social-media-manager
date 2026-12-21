"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiPatchJson } from "@/lib/api";
import { RunAgentButton } from "./RunAgentButton";
import { useConfirm } from "@/components/FormKitConfirm";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";

/**
 * Pause/start with optimistic status (Wave 21): the button flips the
 * moment it is tapped instead of waiting for PATCH + router.refresh;
 * a failure rolls back to the server status and shows the error.
 * The prop stays the source of truth after refresh.
 */
export function AgentControls({
  agentId,
  status,
  previewMode = false,
}: {
  agentId: number;
  status: string;
  previewMode?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [optimistic, setOptimistic] = useState<string | null>(null);
  const [locale] = useLocale();
  const router = useRouter();
  const { ask, confirmElement } = useConfirm();
  const shown = optimistic ?? status;

  function toggle() {
    if (shown !== "active") {
      ask({
        title: td(locale, "startThisAgentQ", "Start this agent?"),
        body: previewMode
          ? td(locale, "startReviewBody", "It starts in review mode. Generated posts will require approval.")
          : td(locale, "startAutoBody", "Reviewed configuration and daily limits will be used, and approved content can publish to Facebook."),
        confirmLabel: td(locale, "startAgent", "Start agent"),
        onConfirm: () => void applyToggle(),
      });
      return;
    }
    void applyToggle();
  }

  async function applyToggle() {
    const next = shown === "active" ? "paused" : "active";
    setOptimistic(next);
    setBusy(true);
    setError("");
    try {
      await apiPatchJson("/agents/" + agentId, { status: next });
      router.refresh();
    } catch (e) {
      setOptimistic(null);
      setError(e instanceof Error ? e.message : td(locale, "couldNotUpdateAgent", "Could not update agent"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      {confirmElement}
      <div className="flex flex-wrap gap-2">
        <Link className="action" href={"/agents/" + agentId}>
          {td(locale, "editConfiguration", "Edit configuration")}
        </Link>
        <button className="action" disabled={busy} onClick={() => void toggle()}>
          {shown === "active" ? td(locale, "pauseAgent", "Pause agent") : td(locale, "startAgent", "Start agent")}
        </button>
      </div>
      {shown === "active" ? <RunAgentButton agentId={agentId} /> : null}
      {error ? (
        <p role="alert" className="break-words text-sm text-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
