"use client";

import { useId, useState } from "react";

export type PacingGroup = {
  label: string;
  entries: { key: string; value: string }[];
};

/**
 * Pacing (read-only) rendered as collapsed groups — one per niche (or per
 * top-level key of the GET /pacing payload). The payload is dozens of
 * niches with a dozen keys each, so rendering every key as its own row
 * made the Learning-loop tab ~4,000px of dense JSON. Groups start
 * collapsed with a short summary line (niche + key count); tapping a
 * group expands it to show every key/value, nothing hidden. Expand all /
 * Collapse all cover the whole list at once.
 */
export function PacingGroups({ groups }: { groups: PacingGroup[] }) {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [open, setOpen] = useState<ReadonlySet<string>>(() => new Set());

  if (groups.length === 0) {
    return (
      <div className="p-5 text-sm text-muted-2">
        No measured data yet. Pacing parameters appear here once the pacing API returns them.
      </div>
    );
  }

  const toggle = (label: string) =>
    setOpen((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  const expandAll = () => setOpen(new Set(groups.map((g) => g.label)));
  const collapseAll = () => setOpen(new Set());

  return (
    <div className="p-5">
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="text-xs text-muted-2">
          {groups.length} {groups.length === 1 ? "group" : "groups"} · {open.size} expanded
        </span>
        <span className="flex gap-3">
          <button
            type="button"
            onClick={expandAll}
            className="text-xs text-muted underline underline-offset-2 hover:text-foreground/85"
          >
            Expand all
          </button>
          <button
            type="button"
            onClick={collapseAll}
            className="text-xs text-muted underline underline-offset-2 hover:text-foreground/85"
          >
            Collapse all
          </button>
        </span>
      </div>
      <div className="space-y-2">
        {groups.map((group, groupIndex) => {
          const isOpen = open.has(group.label);
          const count = group.entries.length;
          return (
            <div
              key={group.label}
              className="overflow-hidden rounded-xl border border-stroke bg-inset"
            >
              <button
                type="button"
                aria-expanded={isOpen}
                aria-controls={isOpen ? `pacing-group-${uid}-${groupIndex}` : undefined}
                onClick={() => toggle(group.label)}
                className="flex min-h-11 w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm text-foreground/75 hover:bg-surface"
              >
                <span className="min-w-0">
                  <span className="font-medium text-foreground/85">{group.label}</span>
                  <span className="ml-2 text-xs text-muted-2">
                    {count} {count === 1 ? "key" : "keys"}
                  </span>
                </span>
                <span aria-hidden="true" className="shrink-0 text-xs text-muted-2">
                  {isOpen ? "▾" : "▸"}
                </span>
              </button>
              {isOpen ? (
                <div id={`pacing-group-${uid}-${groupIndex}`} className="space-y-1 border-t border-stroke px-3 py-2">
                  {group.entries.map((entry) => (
                    <div
                      key={entry.key}
                      className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-sm"
                    >
                      <span className="shrink-0 font-mono text-xs text-foreground/85">
                        {entry.key}
                      </span>
                      <span className="min-w-0 flex-1 break-words text-xs text-muted-2">
                        {entry.value}
                      </span>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
