"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson } from "@/lib/api";
import { bool, cleanRows, droppedNote, isRec, str } from "@/lib/api-shape";
import { openHelp } from "@/lib/help-open";
import { HelpTip } from "./HelpTip";

/** Wave 23: per-step time + help topic, so first run sets expectations
 *  and every step can explain itself without leaving the dashboard. */
const STEP_META: Record<string, { minutes: number; topic: string; tip: string }> = {
  connect_page: { minutes: 2, topic: "connect-page", tip: "You sign in on Facebook itself — this app never sees your password. Instagram must be professional and linked to the Page." },
  create_agent: { minutes: 2, topic: "presets-skip", tip: "Pick a quick-start preset, then Skip to review — 2–3 clicks. Everything stays editable later." },
  pick_templates: { minutes: 1, topic: "templates", tip: "Pick favourites or leave the full set. Every slide/frame must carry real content or the quality check holds it." },
  configure_ai: { minutes: 2, topic: "quota-ai-keys", tip: "Free options first: Muse gateway (no key, queued) or a free Gemini/Groq key for instant writing." },
  first_post: { minutes: 3, topic: "studio-fast", tip: "Make one test post and check every slide/frame with your own eyes before trusting automation." },
  enable_schedule: { minutes: 1, topic: "approval-quality", tip: "Approval is OFF by default — agents post alone after the quality check. Turn approval ON at first if you want to read drafts." },
};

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
function cleanOnboarding(raw: unknown): { data: Onboarding; dropped: number } {
  // Wave 69: whole payload wrong = the existing load-error + Try
  // again; bad steps drop + count, counts derive from shown steps.
  if (!isRec(raw) || !Array.isArray(raw.steps)) {
    throw new Error("Your setup progress came back incomplete.");
  }
  const { rows, dropped } = cleanRows(raw.steps, (row) => {
    const key = str(row.key, "", 100);
    const href = typeof row.href === "string" && row.href.startsWith("/")
      ? row.href.slice(0, 300) : "";
    if (!key || !href) return null;
    return {
      key, label: str(row.label, key, 200),
      description: str(row.description, "", 1000), href,
      action: str(row.action, "Open", 100), done: bool(row.done),
    } satisfies Step;
  }, (row) => row.key);
  return {
    dropped,
    data: {
      steps: rows,
      completed_count: rows.filter((s) => s.done).length,
      total_steps: rows.length,
      all_done: rows.length > 0 && rows.every((s) => s.done),
      dismissed: bool(raw.dismissed),
    },
  };
}

export function OnboardingChecklist() {
  const [data, setData] = useState<Onboarding | null>(null);
  const [dropped, setDropped] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<unknown>("/workspace/onboarding")
      .then((value) => {
        if (cancelled) return;
        const cleaned = cleanOnboarding(value);
        setData(cleaned.data); setDropped(cleaned.dropped);
      })
      .catch((e) => {
        if (!cancelled) setError(e instanceof Error ? e.message : "Could not load setup progress.");
      });
    return () => { cancelled = true; };
  }, []);

  const [justDismissed, setJustDismissed] = useState(false);

  async function setDismissed(value: boolean) {
    setBusy(true);
    try {
      const cleaned = cleanOnboarding(
        await apiPatchJson<unknown>("/workspace/onboarding", { dismissed: value }));
      setData(cleaned.data); setDropped(cleaned.dropped);
      setJustDismissed(value);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update the checklist.");
    } finally {
      setBusy(false);
    }
  }

  if (!data) {
    return error ? (
      <section aria-label="Getting started" className="panel flex flex-wrap items-center justify-between gap-3 text-sm" role="alert">
        <span className="text-danger">
          Your setup checklist could not be loaded. {error}{" "}
          <span className="text-muted">Nothing is lost — check your connection, give a sleeping free server ~40 seconds to wake, then try again. You can also keep going: connect a Page from Pages, or create an agent from Agents.</span>
        </span>
        <span className="flex flex-wrap gap-2">
          <button type="button" className="action min-h-11" onClick={() => openHelp("getting-started")}>Get help</button>
          <button type="button" className="action min-h-11" onClick={() => window.location.reload()}>Try again</button>
        </span>
      </section>
    ) : null;
  }
  if (data.dismissed) {
    // Wave 75: a returning user mid-setup who dismissed the checklist
    // still gets a one-line resume — where they left off + the next
    // step — instead of a dashboard with no way back into setup.
    const resumeStep = data.steps.find((s) => !s.done);
    if (!justDismissed && resumeStep) {
      return (
        <section aria-label="Pick up where you left off" className="panel flex flex-wrap items-center justify-between gap-3 text-sm">
          <span className="min-w-0">
            <strong className="font-medium">Pick up where you left off:</strong>{" "}
            <span className="text-muted">{data.completed_count} of {data.total_steps} setup steps done — next is {resumeStep.label.toLowerCase()}.</span>
          </span>
          <span className="flex flex-wrap gap-2">
            <Link href={resumeStep.href} className="action action-primary min-h-11">Next: {resumeStep.action}</Link>
            <button type="button" className="action min-h-11" disabled={busy}
              onClick={() => void setDismissed(false)}>
              {busy ? "Reopening…" : "Show checklist"}
            </button>
          </span>
        </section>
      );
    }
    // Wave 13B: dismissing used to be a dead end (reopen hid in
    // Account). Offer an immediate Undo instead.
    return justDismissed ? (
      <section aria-label="Getting started dismissed" className="panel flex flex-wrap items-center justify-between gap-3 text-sm">
        <span className="text-muted">Setup checklist hidden. Reopen it any time from Account → Backup &amp; app.</span>
        <button type="button" className="action min-h-11" disabled={busy}
          onClick={() => void setDismissed(false)}>
          {busy ? "Reopening…" : "Undo"}
        </button>
      </section>
    ) : null;
  }

  const pct = data.total_steps ? Math.round((data.completed_count / data.total_steps) * 100) : 0;
  const nextStep = data.steps.find((s) => !s.done);
  const minutesLeft = data.steps.filter((s) => !s.done)
    .reduce((sum, s) => sum + (STEP_META[s.key]?.minutes ?? 2), 0);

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
              : `${data.completed_count} of ${data.total_steps} steps done (${pct}%)${nextStep ? ` — next: ${nextStep.label.toLowerCase()}` : ""}. About ${minutesLeft} min left. Press ? for help any time.`}
          </p>
        </div>
        <span className="flex flex-wrap gap-2">
          {nextStep ? (
            <Link href={nextStep.href} className="action action-primary min-h-11">
              Next: {nextStep.action}
            </Link>
          ) : null}
          <button type="button" className="action min-h-11" aria-keyshortcuts="?" onClick={() => openHelp("getting-started")}>
            Help
          </button>
          <button type="button" className="action min-h-11" disabled={busy} onClick={() => void setDismissed(true)}>
            {busy ? "Hiding…" : "Dismiss"}
          </button>
        </span>
      </div>
      <div
        className="mt-3 h-2 overflow-hidden rounded-full bg-inset-2"
        role="progressbar" aria-valuenow={data.completed_count}
        aria-valuemin={0} aria-valuemax={data.total_steps}
        aria-label="Setup progress"
      >
        <div className="h-full rounded-full bg-[var(--accent-2)] transition-[width] duration-300 ease-out motion-reduce:transition-none" style={{ width: `${pct}%` }} />
      </div>
      {error ? <p role="alert" className="mt-3 text-sm text-danger">{error}</p> : null}
      {dropped > 0 ? <p role="alert" className="mt-3 text-sm text-warning">{droppedNote(dropped, "setup step")}</p> : null}
      <ol className="mt-4 grid grid-cols-1 gap-2 min-[480px]:grid-cols-2 sm:gap-3 lg:grid-cols-3">
        {data.steps.map((step, index) => (
          <li
            key={step.key}
            className={`rounded-xl border p-3 sm:p-4 ${step.done ? "border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_6%,transparent)]" : step.key === nextStep?.key ? "border-stroke-2 bg-inset ring-1 ring-stroke-2" : "border-stroke bg-inset"}`}
            aria-current={!step.done && step.key === nextStep?.key ? "step" : undefined}
          >
            <div className="flex items-center gap-2 text-xs text-muted-2">
              <span
                aria-hidden="true"
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${step.done ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] text-success" : "border-stroke-2"}`}
              >
                {step.done ? "✓" : index + 1}
              </span>
              <span className="font-medium text-foreground/80">{step.label}</span>
              {STEP_META[step.key] ? (
                <HelpTip label={step.label} text={STEP_META[step.key].tip} topic={STEP_META[step.key].topic} />
              ) : null}
              {!step.done && STEP_META[step.key] ? (
                <span className="ml-auto text-[11px]">~{STEP_META[step.key].minutes} min</span>
              ) : null}
              {step.key === nextStep?.key ? <span className="ml-auto text-[11px] font-medium">Next</span> : null}
            </div>
            <p className="mt-2 text-sm text-muted">{step.done ? `Done — ${step.description}` : step.description}</p>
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
      {!data.all_done ? (
        <p className="mt-3 text-sm text-muted">
          Stuck on a step?{" "}
          <button type="button" className="min-h-11 font-medium text-foreground underline underline-offset-2"
            onClick={() => openHelp(nextStep ? STEP_META[nextStep.key]?.topic : "getting-started")}>
            Open help for {nextStep ? nextStep.label.toLowerCase() : "getting started"}
          </button>
          {" "}— or search help for the exact error you see.
        </p>
      ) : null}
    </section>
  );
}
