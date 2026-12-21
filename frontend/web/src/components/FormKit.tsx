"use client";

// Wave 15 — shared form/table speed kit. Adopt incrementally:
//  useAutosaveDraft  — drafts survive refresh/crash, restore banner data
//  (toasts + DateRangePresets live in FormKitToast.tsx — wave 90 split)
//  (ConfirmDialog/useConfirm live in FormKitConfirm.tsx — wave 96 split)
//  SearchableSelect  — type-to-filter select (↑↓ Enter Esc, combobox ARIA)
//  (DateTimePresets live in DateTimePresets.tsx — wave 96 split)
//  FieldError        — inline validation message wired via aria-describedby
//  SortHeader        — sortable table header with aria-sort
//  Pager             — pagination bar (prev/next + page-size select)
//  ColumnPrefs       — show/hide columns, persisted
import {
  useCallback, useEffect, useId, useMemo, useRef, useState,
  type KeyboardEvent, type ReactNode,
} from "react";
import {
  readPref, writePref, type SortDir,
} from "@/lib/form-utils";

/* ---------------- autosave drafts ---------------- */
export function useAutosaveDraft(key: string, value: string, enabled = true) {
  const [restored, setRestored] = useState<string | null>(null);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const first = useRef(true);
  useEffect(() => {
    if (!enabled) return;
    try {
      const raw = localStorage.getItem(key);
      if (raw) {
        const parsed = JSON.parse(raw) as { value?: string };
        if (parsed.value && parsed.value !== value) {
          const draft = parsed.value;
          setTimeout(() => setRestored(draft), 0);
        }
      }
    } catch { /* ignore */ }
    // only on mount / key change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled]);
  useEffect(() => {
    if (!enabled || restored !== null) return; // never clobber a pending restore
    if (first.current) { first.current = false; return; }
    const t = setTimeout(() => {
      try {
        if (value.trim()) {
          localStorage.setItem(key, JSON.stringify({ value, at: Date.now() }));
          setSavedAt(new Date());
        } else {
          localStorage.removeItem(key);
          setSavedAt(null);
        }
      } catch { /* ignore */ }
    }, 600);
    return () => clearTimeout(t);
  }, [key, value, enabled, restored]);
  const clearDraft = useCallback(() => {
    try { localStorage.removeItem(key); } catch { /* ignore */ }
    setRestored(null);
    setSavedAt(null);
  }, [key]);
  return { restored, savedAt, clearDraft, dismissRestored: () => setRestored(null) };
}

export function DraftBanner({ onRestore, onDiscard }: { onRestore: () => void; onDiscard: () => void }) {
  return (
    <div role="status" className="flex flex-wrap items-center gap-2 rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_8%,transparent)] px-3 py-2 text-xs text-warning">
      <span className="min-w-0 flex-1">Unsaved draft from before is saved on this device.</span>
      <button type="button" onClick={onRestore} className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 font-medium text-foreground/85 hover:bg-surface-2">Restore draft</button>
      <button type="button" onClick={onDiscard} className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-foreground/75 hover:bg-surface-2">Discard</button>
    </div>
  );
}

/* ---------------- toasts with undo/action ---------------- */
/* ---------------- inline validation ---------------- */
export function FieldError({ id, error }: { id: string; error: string | null }) {
  if (!error) return null;
  return <p id={id} role="alert" className="mt-1 text-xs font-medium text-danger">{error}</p>;
}

/* ---------------- searchable select ---------------- */
const popoverCls =
  "absolute z-30 mt-1 w-full rounded-xl border border-stroke bg-popover shadow-lg";
export type SelectOption = { value: string; label: string };
export function SearchableSelect({
  label, value, options, onChange, placeholder = "Type to search…", allowEmptyLabel,
}: {
  label: string; value: string; options: SelectOption[];
  onChange: (value: string) => void; placeholder?: string; allowEmptyLabel?: string;
}) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [highlight, setHighlight] = useState(0);
  const all = useMemo(
    () => (allowEmptyLabel ? [{ value: "", label: allowEmptyLabel }, ...options] : options),
    [options, allowEmptyLabel],
  );
  const selected = all.find((o) => o.value === value);
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return q ? all.filter((o) => o.label.toLowerCase().includes(q)) : all;
  }, [all, query]);
  // Wave 79: arrowing past the visible slice of the listbox left
  // aria-activedescendant pointing at an off-screen option.
  useEffect(() => {
    if (open) document.getElementById(`${id}-opt-${highlight}`)
      ?.scrollIntoView({ block: "nearest" });
  }, [open, highlight, id]);
  const choose = (option: SelectOption) => {
    onChange(option.value);
    setQuery("");
    setOpen(false);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setOpen(true);
      setHighlight((h) => {
        const next = h + (e.key === "ArrowDown" ? 1 : -1);
        return Math.min(Math.max(0, next), Math.max(0, filtered.length - 1));
      });
    } else if (e.key === "Enter" && open && filtered[highlight]) {
      e.preventDefault();
      choose(filtered[highlight]);
    } else if (e.key === "Home" && open) {
      e.preventDefault();
      setHighlight(0);
    } else if (e.key === "End" && open) {
      e.preventDefault();
      setHighlight(Math.max(0, filtered.length - 1));
    } else if (e.key === "Escape") {
      setQuery("");
      setOpen(false);
    }
  };
  return (
    <div className="relative">
      <label htmlFor={id} className="block text-xs text-muted">{label}</label>
      <input id={id} role="combobox" aria-expanded={open}
        aria-controls={open && filtered.length ? `${id}-list` : undefined}
        aria-autocomplete="list"
        aria-activedescendant={open && filtered[highlight] ? `${id}-opt-${highlight}` : undefined}
        autoComplete="off" placeholder={selected ? selected.label : placeholder}
        value={open ? query : selected?.label ?? ""}
        onFocus={() => { setOpen(true); setQuery(""); setHighlight(Math.max(0, all.findIndex((o) => o.value === value))); }}
        onBlur={() => setTimeout(() => { setOpen(false); setQuery(""); }, 150)}
        onChange={(e) => { setQuery(e.target.value); setOpen(true); setHighlight(0); }}
        onKeyDown={onKeyDown}
        className="field mt-1 min-h-11" />
      {open && filtered.length ? (
        <ul id={`${id}-list`} role="listbox" aria-label={label}
          className={`${popoverCls} max-h-64 overflow-auto p-1`}>
          {filtered.slice(0, 50).map((option, i) => (
            <li key={option.value || "__empty"} id={`${id}-opt-${i}`} role="option"
              aria-selected={option.value === value}
              onMouseDown={(e) => { e.preventDefault(); choose(option); }}
              onMouseEnter={() => setHighlight(i)}
              className={`flex min-h-11 cursor-pointer items-center rounded-lg px-3 py-2 text-sm ${i === highlight ? "bg-surface-2" : ""} ${option.value === value ? "font-semibold" : ""}`}>
              {option.label}
            </li>
          ))}
          {filtered.length > 50 ? <li className="px-3 py-2 text-xs text-muted">Keep typing to narrow {filtered.length} matches…</li> : null}
        </ul>
      ) : open ? (
        <p role="status" className={`${popoverCls} px-3 py-2 text-sm text-muted`}>No matches for “{query}”.</p>
      ) : null}
    </div>
  );
}

/* ---------------- table: sort header, pager, column prefs ---------------- */
export function SortHeader({ label, active, dir, onSort, className = "" }: {
  label: string; active: boolean; dir: SortDir; onSort: () => void; className?: string;
}) {
  return (
    <th scope="col" aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : undefined}
      className={`px-3 py-3 font-medium ${className}`}>
      <button type="button" onClick={onSort}
        aria-label={`Sort by ${label}${active ? `, currently ${dir === "asc" ? "ascending" : "descending"}` : ""}`}
        className="inline-flex min-h-11 items-center gap-1 rounded-lg px-1 text-left hover:text-foreground">
        {label}<span aria-hidden="true">{active ? (dir === "asc" ? "↑" : "↓") : "↕"}</span>
      </button>
    </th>
  );
}

export function Pager({ page, totalPages, from, to, total, pageSize, onPage, onPageSize }: {
  page: number; totalPages: number; from: number; to: number; total: number;
  pageSize: number; onPage: (page: number) => void; onPageSize: (size: number) => void;
}) {
  if (!total) return null;
  const btn = "min-h-11 min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2 disabled:opacity-50";
  return (
    <nav aria-label="Table pages" className="flex flex-wrap items-center gap-2 border-t border-stroke px-5 py-3 text-xs text-muted">
      <span aria-live="polite">Showing {from}–{to} of {total}</span>
      <span className="flex-1" />
      <label className="flex items-center gap-1">Per page
        <select value={pageSize} onChange={(e) => onPageSize(Number(e.target.value))}
          className="min-h-11 rounded-lg border border-stroke bg-inset px-2 py-1 text-xs text-foreground">
          {[10, 25, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
        </select>
      </label>
      <button type="button" className={btn} disabled={page <= 1} onClick={() => onPage(page - 1)}>← Prev</button>
      <span>Page {page} of {totalPages}</span>
      <button type="button" className={btn} disabled={page >= totalPages} onClick={() => onPage(page + 1)}>Next →</button>
    </nav>
  );
}

export function useColumnPrefs(storageKey: string, columns: { id: string; label: string }[]) {
  const [hidden, setHidden] = useState<string[]>(() =>
    typeof window === "undefined" ? [] : readPref<string[]>(storageKey, []));
  const toggle = useCallback((id: string) => {
    setHidden((prev) => {
      const next = prev.includes(id) ? prev.filter((c) => c !== id) : [...prev, id];
      writePref(storageKey, next);
      return next;
    });
  }, [storageKey]);
  const visible = useCallback((id: string) => !hidden.includes(id), [hidden]);
  const control: ReactNode = (
    <details className="relative" onKeyDown={(e) => {
      if (e.key === "Escape" && e.currentTarget.open) {
        e.preventDefault();
        e.currentTarget.open = false;
        e.currentTarget.querySelector("summary")?.focus();
      }
    }}>
      <summary className="flex min-h-11 cursor-pointer list-none items-center rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2">Columns</summary>
      <div className="absolute right-0 z-30 mt-1 w-48 rounded-xl border border-stroke bg-popover p-2 shadow-lg">
        {columns.map((col) => (
          <label key={col.id} className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg px-2 text-sm hover:bg-surface-2">
            <input type="checkbox" checked={visible(col.id)} onChange={() => toggle(col.id)} />
            {col.label}
          </label>
        ))}
      </div>
    </details>
  );
  return { visible, control };
}

/** Enter submits / Esc clears-or-blurs for single-line filter & search inputs. */
export function filterInputKeys(onEnter: () => void, onEscape: () => void) {
  return (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") { e.preventDefault(); onEnter(); }
    else if (e.key === "Escape") { e.preventDefault(); onEscape(); }
  };
}
