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
  stepLabel,
}: {
  steps: WizardStepDef[];
  current: number;
  furthest: number;
  onStep: (index: number) => void;
  /** Wave 80: pre-formatted localized labels from callers that
   *  translate; English defaults keep this shared chunk
   *  i18n-free for agents/new perf headroom. */
  stepLabel?: string;
}) {
  const pct = steps.length > 1 ? Math.round(current / (steps.length - 1) * 100) : 100;
  const stepOf = stepLabel ??
    `Step ${current + 1} of ${steps.length} — ${steps[current]?.label ?? ""}`;
  const rootRef = useRef<HTMLDivElement>(null);
  const previousStep = useRef(current);
  useEffect(() => {
    // Step changes land at the top of the wizard, not wherever the
    // previous step happened to be scrolled to. Guard on the step
    // actually changing: a remount (tab switch back, StrictMode
    // re-effect) must not steal focus from wherever the user is.
    if (previousStep.current === current) return;
    previousStep.current = current;
    rootRef.current?.scrollIntoView({ block: "start", behavior: "instant" as ScrollBehavior });
    // Move focus too: the Next/Back button that was just pressed may
    // unmount or change meaning on the new step, which otherwise drops
    // keyboard/screen-reader users back to <body> with no announcement.
    rootRef.current?.focus({ preventScroll: true });
  }, [current]);
  return (
    <div ref={rootRef} tabIndex={-1} role="group" className="scroll-mt-4 space-y-3" aria-label={stepOf}>
      <div className="flex items-center justify-between gap-3 text-sm">
        <span className="font-medium">
          {stepOf}
        </span>
        <span className="text-sm text-muted">{pct + "% done"}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
        <div className="h-full rounded-full bg-[var(--accent-2)] transition-[width] duration-300" style={{ width: `${pct}%` }} />
      </div>
      {/* Equal-width pills: flex-wrap used to orphan the last step
          (agent wizard step 6 alone on its own row). flex-1 with a
          ~30% basis gives balanced rows on mobile and one even row
          on desktop, whatever the step count. */}
      <ol className="flex flex-wrap items-stretch gap-1.5">
        {steps.map((s, i) => {
          const state = i < current ? "done" : i === current ? "current" : "todo";
          const reachable = i <= furthest;
          return (
            <li key={s.id} className="min-w-0 flex-1 basis-[30%] sm:basis-0">
              <button
                type="button"
                disabled={!reachable || i === current}
                onClick={() => onStep(i)}
                aria-current={state === "current" ? "step" : undefined}
                title={s.hint || s.label}
                className={`flex min-h-11 w-full items-center justify-center gap-1.5 rounded-full border px-2.5 py-1 text-xs disabled:cursor-default ${
                  state === "current"
                    ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] font-semibold text-success"
                    : state === "done"
                      ? "border-stroke-2 bg-surface text-foreground/70 hover:bg-surface-2"
                      : "border-stroke bg-transparent text-muted"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                    state === "current" ? "bg-[var(--accent-2)] text-[var(--background)]" : state === "done" ? "bg-surface-3 text-foreground" : "bg-surface-2 text-muted"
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
      {steps[current]?.hint ? <p className="text-sm text-muted">{steps[current].hint}</p> : null}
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
  onSkip,
  skipLabel = "Skip — use defaults",
  skipDisabled = false,
  sticky = true,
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
  /** Wave 13B: optional fast path past optional steps (defaults are
   *  already filled in, so walking every step is pure friction). */
  onSkip?: () => void;
  skipLabel?: string;
  skipDisabled?: boolean;
  /** Wave 26: set false when the step already has its own sticky
   *  action bar (Studio publish) — two sticky bars at the same bottom
   *  offset overlap into an unreadable stack. */
  sticky?: boolean;
}) {
  return (
    /* Anchored to the form: a divider ties Back/Next to the step above
       instead of floating detached at the edges. */
    /* Wave 26: Back/Next stick in thumb reach on mobile instead of
       sitting below the fold at the end of a long step. */
    <div className={`${sticky ? "sticky-action-bar" : ""} flex flex-col-reverse gap-2 sm:flex-row sm:justify-between sm:border-t sm:border-stroke sm:pt-4`}>
      {backHidden ? <span className="hidden sm:block" /> : (
        <button type="button" onClick={onBack} disabled={busy} className="action flex-1 sm:flex-none sm:px-6">
          ← {backLabel}
        </button>
      )}
      {onSkip ? (
        <button
          type="button"
          onClick={onSkip}
          disabled={skipDisabled || busy}
          className="action flex-1 sm:flex-none sm:px-6"
        >
          {skipLabel}
        </button>
      ) : null}
      {nextHidden ? null : (
        <button
          type="button"
          onClick={onNext}
          disabled={nextDisabled || busy}
          className={`flex-1 sm:flex-none sm:px-8 ${nextPrimary ? "action action-primary" : "action"}`}
        >
          {busy ? <span role="status">Working…</span> : nextLabel}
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
      <div aria-hidden="true" className="mx-auto flex h-14 w-14 items-center justify-center rounded-full border border-[color-mix(in_srgb,var(--success)_50%,transparent)] bg-[color-mix(in_srgb,var(--success)_13%,transparent)] text-2xl text-success">
        ✓
      </div>
      <h3 className="text-lg font-semibold">{title}</h3>
      {message ? <p className="mx-auto max-w-md text-sm text-muted">{message}</p> : null}
      {children ? <div className="flex flex-wrap justify-center gap-2 pt-1">{children}</div> : null}
    </div>
  );
}
