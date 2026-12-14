"use client";

import { useEffect, useRef, type ReactNode } from "react";

export type WizardStepDef = { id: string; label: string; hint?: string };

/**
 * Shared guided-flow chrome for the whole app.
 *
 * One focused step per screen, a visible progress indicator, Back/Next in
 * normal flow at the bottom of the step (never a floating bar — a floating
 * bar covers form fields while scrolling), and state that lives in the
 * parent so going Back never loses what the user typed. Steps the user has
 * already reached are clickable; future steps are not.
 */
export function WizardProgress({
  steps,
  current,
  furthest,
  onStep,
}: {
  steps: WizardStepDef[];
  current: number;
  furthest: number;
  onStep: (index: number) => void;
}) {
  const pct = steps.length > 1 ? Math.round((current / (steps.length - 1)) * 100) : 100;
  const rootRef = useRef<HTMLDivElement>(null);
  const mounted = useRef(false);
  useEffect(() => {
    // Step changes land at the top of the wizard, not wherever the
    // previous step happened to be scrolled to.
    if (!mounted.current) { mounted.current = true; return; }
    rootRef.current?.scrollIntoView({ block: "start", behavior: "instant" as ScrollBehavior });
  }, [current]);
  return (
    <div ref={rootRef} className="scroll-mt-4 space-y-3" aria-label="Progress">
      <div className="flex items-center justify-between gap-3 text-sm">
        <span className="font-medium text-white/85">
          Step {current + 1} of {steps.length} — {steps[current]?.label}
        </span>
        <span className="shrink-0 text-xs text-white/50">{pct}% done</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
        <div className="h-full rounded-full bg-emerald-400 transition-[width] duration-300" style={{ width: `${pct}%` }} />
      </div>
      <ol className="flex flex-wrap items-center gap-1.5">
        {steps.map((s, i) => {
          const state = i < current ? "done" : i === current ? "current" : "todo";
          const reachable = i <= furthest;
          return (
            <li key={s.id} className="flex items-center gap-1.5">
              {i > 0 ? <span className="hidden h-px w-3 bg-white/15 sm:block" aria-hidden="true" /> : null}
              <button
                type="button"
                disabled={!reachable || i === current}
                onClick={() => onStep(i)}
                aria-current={state === "current" ? "step" : undefined}
                title={s.hint || s.label}
                className={`flex min-h-8 items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs disabled:cursor-default ${
                  state === "current"
                    ? "border-emerald-400/60 bg-emerald-400/15 font-semibold text-emerald-100"
                    : state === "done"
                      ? "border-white/15 bg-white/5 text-white/70 hover:bg-white/10"
                      : "border-white/10 bg-transparent text-white/40"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${
                    state === "current" ? "bg-emerald-400 text-black" : state === "done" ? "bg-white/20 text-white" : "bg-white/10 text-white/50"
                  }`}
                >
                  {state === "done" ? "✓" : i + 1}
                </span>
                <span className="max-w-28 truncate sm:max-w-none">{s.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
      {steps[current]?.hint ? <p className="text-sm text-white/60">{steps[current].hint}</p> : null}
    </div>
  );
}

export function WizardNav({
  onBack,
  onNext,
  nextLabel = "Next",
  backLabel = "Back",
  nextDisabled = false,
  nextHidden = false,
  backHidden = false,
  busy = false,
  nextPrimary = true,
}: {
  onBack?: () => void;
  onNext?: () => void;
  nextLabel?: string;
  backLabel?: string;
  nextDisabled?: boolean;
  nextHidden?: boolean;
  backHidden?: boolean;
  busy?: boolean;
  nextPrimary?: boolean;
}) {
  return (
    <div className="flex flex-col-reverse gap-2 pt-2 sm:flex-row sm:justify-between">
      {backHidden ? <span className="hidden sm:block" /> : (
        <button type="button" onClick={onBack} disabled={busy} className="action flex-1 sm:flex-none sm:px-6">
          ← {backLabel}
        </button>
      )}
      {nextHidden ? null : (
        <button
          type="button"
          onClick={onNext}
          disabled={nextDisabled || busy}
          className={`flex-1 sm:flex-none sm:px-8 ${nextPrimary ? "action action-primary" : "action"}`}
        >
          {busy ? "Working…" : nextLabel}
        </button>
      )}
    </div>
  );
}

/** Completion state shown as the last wizard step. */
export function WizardDone({
  title,
  message,
  children,
}: {
  title: string;
  message?: string;
  children?: ReactNode;
}) {
  return (
    <div className="space-y-4 py-4 text-center">
      <div aria-hidden="true" className="mx-auto flex h-14 w-14 items-center justify-center rounded-full border border-emerald-400/50 bg-emerald-400/15 text-2xl text-emerald-200">
        ✓
      </div>
      <h3 className="text-lg font-semibold">{title}</h3>
      {message ? <p className="mx-auto max-w-md text-sm text-white/65">{message}</p> : null}
      {children ? <div className="flex flex-wrap justify-center gap-2 pt-1">{children}</div> : null}
    </div>
  );
}
