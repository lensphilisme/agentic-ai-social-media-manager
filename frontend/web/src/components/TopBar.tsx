import type { ReactNode } from "react";

export function TopBar({ title, right }: { title: string; right?: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col items-start justify-between gap-3 sm:flex-row sm:gap-4">
      <h1 className="min-w-0 break-words font-serif text-xl tracking-tight sm:text-2xl">{title}</h1>
      {right ? <div className="flex w-full max-w-full flex-wrap gap-2 sm:w-auto">{right}</div> : null}
    </div>
  );
}
