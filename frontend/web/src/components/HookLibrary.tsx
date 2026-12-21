"use client";

import { useCallback, useState } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";

export type HookItem = {
  id: string;
  hook: string;
  pattern: string;
  pattern_label: string;
  template: string;
  creator: string;
  platform: string;
  category: string;
  format: string;
  title: string;
  url: string | null;
  why_it_worked: string;
  credit: string;
  usage_note: string;
};

type Facet = { value: string; label?: string; count: number };
type HookSearchResponse = {
  total: number;
  library_total: number;
  bank_total: number;
  items: HookItem[];
  facets: { pattern: Facet[]; category: Facet[]; format: Facet[]; platform: Facet[] };
  note: string;
};

type HookInsertResponse = {
  ok: boolean;
  text: string;
  inserted: boolean;
  credit: string;
  hook: HookItem;
};

export type HookTarget = "caption" | "script" | "instructions";

const TARGET_LABEL: Record<HookTarget, string> = {
  caption: "Insert hook into caption",
  script: "Insert hook into script",
  instructions: "Add hook style to instructions",
};

/**
 * Wave 7 hook library: viral-bank opening lines surfaced as patterns.
 * The creator's line is shown for study with credit/source; inserting
 * adds the editable fill-in template (via /workspace/hooks/insert),
 * never the original line verbatim.
 */
export function HookLibrary({
  currentText,
  target,
  onApplied,
}: {
  currentText: string;
  target: HookTarget;
  onApplied: (nextText: string, hook: HookItem, inserted: boolean) => void;
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [pattern, setPattern] = useState("");
  const [category, setCategory] = useState("");
  const [format, setFormat] = useState("");
  const [result, setResult] = useState<HookSearchResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [insertingId, setInsertingId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const search = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const params = new URLSearchParams({ limit: "12" });
      if (q.trim()) params.set("q", q.trim());
      if (pattern) params.set("pattern", pattern);
      if (category) params.set("category", category);
      if (format) params.set("format", format);
      setResult(await apiGetJson<HookSearchResponse>(`/workspace/hooks?${params}`));
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not load the hook library.");
    } finally {
      setBusy(false);
    }
  }, [q, pattern, category, format]);

  // Load once when first opened (from the toggle handler below, not an
  // effect); filter changes search on demand via the Search button.
  function toggleOpen() {
    if (!open && !result && !busy) void search();
    setOpen((v) => !v);
  }

  async function insert(hook: HookItem) {
    setInsertingId(hook.id);
    setError("");
    setNotice("");
    try {
      const res = await apiPostJson<HookInsertResponse>("/workspace/hooks/insert", {
        entry_id: hook.id,
        current_text: currentText,
        target,
      });
      onApplied(res.text, res.hook, res.inserted);
      setNotice(
        res.inserted
          ? `Template inserted — replace the [brackets] in your own words. Pattern credit: ${res.credit}`
          : "That hook template is already in the text — nothing duplicated.",
      );
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not insert that hook.");
    } finally {
      setInsertingId("");
    }
  }

  const selectClass =
    "min-h-11 rounded-xl border border-stroke bg-inset px-2 py-2 text-xs text-foreground outline-none focus:border-stroke-2";

  return (
    <div className="rounded-xl border border-stroke bg-inset p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs text-muted-2">
          Hook library — opening-line patterns from the viral bank, with creator credit
        </div>
        <button
          type="button"
          onClick={toggleOpen}
          aria-expanded={open}
          aria-controls={open ? "hook-library-panel" : undefined}
          className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2"
        >
          {open ? "Hide hooks" : "Browse hooks"}
        </button>
      </div>
      {open ? (
        <div id="hook-library-panel" className="mt-3 space-y-3">
          <div className="flex flex-wrap gap-2">
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") void search(); if (e.key === "Escape") setQ(""); }}
              placeholder="Search hooks, creators, topics… (Esc clears)"
              aria-label="Search hooks"
              className="min-h-11 min-w-44 flex-1 rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
            />
            <select value={pattern} onChange={(e) => setPattern(e.target.value)} aria-label="Hook pattern" className={selectClass}>
              <option value="">All patterns</option>
              {(result?.facets.pattern || []).map((f) => (
                <option key={f.value} value={f.value}>{f.label || f.value} ({f.count})</option>
              ))}
            </select>
            <select value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Hook category" className={selectClass}>
              <option value="">All categories</option>
              {(result?.facets.category || []).map((f) => (
                <option key={f.value} value={f.value}>{f.value} ({f.count})</option>
              ))}
            </select>
            <select value={format} onChange={(e) => setFormat(e.target.value)} aria-label="Hook format" className={selectClass}>
              <option value="">All formats</option>
              {(result?.facets.format || []).map((f) => (
                <option key={f.value} value={f.value}>{f.value} ({f.count})</option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void search()}
              disabled={busy}
              className="min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
            >
              {busy ? "Searching…" : "Search"}
            </button>
          </div>
          {error ? <div role="alert" className="text-xs text-warning">{error}</div> : null}
          {notice ? <div role="status" className="text-xs text-success">{notice}</div> : null}
          {result ? (
            <>
              <p className="text-xs text-muted" aria-live="polite">
                {result.total} hook(s) match · {result.note}
              </p>
              <div className="space-y-2">
                {result.items.map((hook) => (
                  <div key={hook.id} className="rounded-xl border border-stroke bg-inset-2 p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-medium text-foreground/85">{hook.pattern_label}</span>
                      <span className="text-muted">{hook.category} · {hook.format}</span>
                    </div>
                    <p className="mt-2 text-sm font-medium text-foreground/90">{hook.template}</p>
                    <p className="mt-1 text-xs italic text-muted">
                      Study example: “{hook.hook}”
                    </p>
                    <p className="mt-1 text-xs text-muted">
                      Credit: {hook.creator} on {hook.platform}
                      {hook.url ? (
                        <> · <a href={hook.url} target="_blank" rel="noreferrer" className="underline" aria-label={`Source post by ${hook.creator} (opens in a new tab)`}>source</a></>
                      ) : null}
                      {hook.why_it_worked ? <> — {hook.why_it_worked}</> : null}
                    </p>
                    <button
                      type="button"
                      onClick={() => void insert(hook)}
                      disabled={insertingId === hook.id}
                      className="mt-2 min-h-11 rounded-xl border border-stroke bg-surface px-3 py-2 text-xs font-medium transition hover:bg-surface-2 disabled:opacity-50"
                    >
                      {insertingId === hook.id ? "Inserting…" : TARGET_LABEL[target]}
                    </button>
                  </div>
                ))}
                {result.items.length === 0 ? (
                  <p className="text-xs text-muted">No hooks match — try a broader search or clear a filter.</p>
                ) : null}
              </div>
            </>
          ) : busy ? (
            <p className="text-xs text-muted">Loading hooks…</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
