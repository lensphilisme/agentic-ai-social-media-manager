"use client";

/**
 * Multi-select for the Pages an agent feeds. Selection order matters:
 * the first selected Page is the primary. Shows the linked Instagram
 * account when the Page has one (Instagram rides on its Facebook Page).
 */
export type SelectablePage = {
  id: number;
  platform: string;
  page_name?: string | null;
  page_id?: string;
  instagram_username?: string | null;
};

export function PageMultiSelect({
  pages,
  selected,
  onChange,
  invalid = false,
  disabled = false,
  describedBy,
}: {
  pages: SelectablePage[];
  selected: number[];
  onChange: (next: number[]) => void;
  invalid?: boolean;
  disabled?: boolean;
  describedBy?: string;
}) {
  const toggle = (id: number, checked: boolean) => {
    onChange(checked ? [...selected, id] : selected.filter((x) => x !== id));
  };
  return (
    <div
      className={`rounded-xl border bg-inset p-2 ${invalid ? "border-[color-mix(in_srgb,var(--danger)_70%,transparent)] ring-2 ring-[color-mix(in_srgb,var(--danger)_30%,transparent)]" : "border-stroke"}`}
      role="group"
      aria-label="Pages this agent feeds"
      aria-describedby={invalid ? describedBy : undefined}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-1 pb-1">
        <span className="text-xs text-muted">
          {selected.length
            ? `${selected.length} page${selected.length === 1 ? "" : "s"} selected — first is primary`
            : "No pages selected"}
        </span>
        <span className="flex gap-2">
          <button
            type="button"
            disabled={disabled || selected.length === pages.length}
            onClick={() => onChange(pages.map((p) => p.id))}
            className="min-h-11 rounded-lg px-2 text-xs font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-40"
          >
            Select all
          </button>
          <button
            type="button"
            disabled={disabled || selected.length === 0}
            onClick={() => onChange([])}
            className="min-h-11 rounded-lg px-2 text-xs font-medium text-foreground underline-offset-2 hover:underline disabled:opacity-40"
          >
            Clear
          </button>
        </span>
      </div>
      <div className="grid gap-1 sm:grid-cols-2">
        {pages.map((p) => {
          const checked = selected.includes(p.id);
          const isPrimary = checked && selected[0] === p.id;
          return (
            <label
              key={p.id}
              className="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-2 py-2 text-sm hover:bg-surface-2"
            >
              <input
                type="checkbox"
                className="h-5 w-5 shrink-0"
                checked={checked}
                disabled={disabled}
                onChange={(e) => toggle(p.id, e.target.checked)}
              />
              <span className="min-w-0">
                <span className="block truncate font-medium text-foreground">
                  {p.page_name || "Unnamed Page"}
                  {isPrimary ? (
                    <span className="ml-2 rounded-full bg-[color-mix(in_srgb,var(--success)_14%,transparent)] px-2 py-0.5 text-[11px] font-semibold text-success">
                      Primary
                    </span>
                  ) : null}
                </span>
                <span className="block truncate text-xs text-muted">
                  Facebook{p.instagram_username ? ` · Instagram @${p.instagram_username}` : ""}
                </span>
              </span>
            </label>
          );
        })}
      </div>
    </div>
  );
}
