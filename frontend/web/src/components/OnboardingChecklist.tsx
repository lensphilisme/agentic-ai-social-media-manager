"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson } from "@/lib/api";

type Step = {
  key: string; label: string; description: string;
  href: string; action: string; done: boolean;
};
type Onboarding = {
  steps: Step[]; completed_count: number; total_steps: number;
  all_done: boolean; dismissed: boolean;
};

/**
 * Onboarding checklist: connect page → create agent → pick templates →
 * first post → enable schedule. Progress is computed from live data and
 * persisted server-side (with the dismissal), so it follows the user
 * across devices. Re-open it any time from Account → Backup & app.
 */
export function OnboardingChecklist() {
  const [data, setData] = useState<Onboarding | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<Onboarding>("/workspace/onboarding")
      .then((value) => { if (!cancelled) setData(value); })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "Could not load setup progress.");
      });
    return () => { cancelled = true; };
  }, []);

  async function dismiss() {
    setBusy(true);
    try {
      setData(await apiPatchJson<Onboarding>("/workspace/onboarding", { dismissed: true }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not dismiss the checklist.");
    } finally {
      setBusy(false);
    }
  }

  if (!data) {
    return error ? (
      <section aria-label="Getting started" className="panel flex flex-wrap items-center justify-between gap-3 text-sm" role="alert">
        <span className="text-danger">Your setup checklist could not be loaded. {error}</span>
        <button type="button" className="action min-h-11" onClick={() => window.location.reload()}>Try again</button>
      </section>
    ) : null;
  }
  if (data.dismissed) return null;

  const pct = data.total_steps ? Math.round((data.completed_count / data.total_steps) * 100) : 0;
  const nextStep = data.steps.find((s) => !s.done);

  return (
    <section aria-label="Getting started checklist" className="rounded-2xl border border-stroke bg-surface p-4 sm:p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-foreground/85">
            {data.all_done ? "Setup complete" : "Get started"}
          </h2>
          <p className="mt-1 text-sm text-muted" role="status">
            {data.all_done
              ? "Every step is done — your agents can run on their own. You can hide this checklist."
              : `${data.completed_count} of ${data.total_steps} steps done${nextStep ? ` — next: ${nextStep.label.toLowerCase()}` : ""}.`}
          </p>
        </div>
        <button type="button" className="action min-h-11" disabled={busy} onClick={() => void dismiss()}>
          {busy ? "Hiding…" : "Dismiss"}
        </button>
      </div>
      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-inset-2"
        role="progressbar" aria-valuenow={data.completed_count}
        aria-valuemin={0} aria-valuemax={data.total_steps}
        aria-label="Setup progress"
      >
        <div className="h-full rounded-full bg-emerald-400/70 transition-all" style={{ width: `${pct}%` }} />
      </div>
      {error ? <p role="alert" className="mt-3 text-sm text-danger">{error}</p> : null}
      <ol className="mt-4 grid grid-cols-1 gap-2 min-[480px]:grid-cols-2 sm:gap-3 lg:grid-cols-3">
        {data.steps.map((step, index) => (
          <li
            key={step.key}
            className={`rounded-xl border p-3 sm:p-4 ${step.done ? "border-emerald-400/30 bg-emerald-400/5" : "border-stroke bg-inset"}`}
            aria-current={!step.done && step.key === nextStep?.key ? "step" : undefined}
          >
            <div className="flex items-center gap-2 text-xs text-muted-2">
              <span
                aria-hidden="true"
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${step.done ? "border-emerald-400/50 text-success" : "border-stroke-2"}`}
              >
                {step.done ? "✓" : index + 1}
              </span>
              <span className="font-medium text-foreground/80">{step.label}</span>
            </div>
            <p className="mt-2 text-sm text-muted">{step.done ? "Done." : step.description}</p>
            {!step.done ? (
              <Link
                href={step.href}
                className="mt-3 inline-flex min-h-11 items-center rounded-xl border border-stroke bg-surface px-3 py-2 text-xs text-foreground/85 hover:bg-surface-2"
              >
                {step.action}
              </Link>
            ) : null}
          </li>
        ))}
      </ol>
    </section>
  );
}
