import type { ReactNode } from "react";

/**
 * Wave 13A: sticky page header. The title + primary action stay in
 * reach on long pages (Studio, Comments, Analytics) instead of
 * scrolling away — acting used to cost a scroll back to the top.
 */
export function TopBar({ title, subtitle, right }: { title: ReactNode; subtitle?: ReactNode; right?: ReactNode }) {
  return (
    <div className="sticky top-[3.75rem] z-30 flex min-w-0 flex-col items-start justify-between gap-2 rounded-2xl border border-stroke bg-popover/90 px-3.5 py-2.5 shadow-[var(--card-shadow)] backdrop-blur sm:flex-row sm:items-center sm:gap-4 sm:px-5 md:top-2 md:py-3">
      <div className="min-w-0">
        <h1 className="min-w-0 break-words font-serif text-xl tracking-tight sm:text-2xl">{title}</h1>
        {subtitle ? <p className="ds-meta mt-0.5 max-w-xl">{subtitle}</p> : null}
      </div>
      {right ? <div className="flex w-full max-w-full flex-wrap gap-2 sm:w-auto">{right}</div> : null}
    </div>
  );
}
