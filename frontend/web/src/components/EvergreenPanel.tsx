"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import type { EvergreenItem, EvergreenResponse } from "@/lib/wave4";
import {
  cleanBulkResponse, filterEvergreen, relativeEligible, sortEvergreen,
  type EvergreenSort,
} from "@/lib/scheduler-ux";
import { bool, cleanRows, droppedNote, idNum, isRec, num, str } from "@/lib/api-shape";

type Draft = { cooldown_days: number; max_recycles: number; vary_caption: boolean };

const STATUS_LABEL: Record<string, string> = {
  off: "Off",
  cooling_down: "Cooling down",
  due: "Due to recycle",
  exhausted: "Recycle cap reached",
  not_published: "Not published",
};

function draftOf(item: EvergreenItem): Draft {
  return {
    cooldown_days: item.cooldown_days || 30,
    max_recycles: item.max_recycles ?? 6,
    vary_caption: item.vary_caption,
  };
}

/**
 * Wave 4 evergreen recycling: mark a published post evergreen
 * (default off) and it is re-scheduled after its cooldown, up to
 * its cap. Optional AI caption variation per post.
 */
function cleanEvergreenItem(row: Record<string, unknown>): EvergreenItem | null {
  const postId = idNum(row.post_id);
  if (postId === null) return null;
  const when = (v: unknown) => (typeof v === "string" ? v : null);
  const variant = isRec(row.pending_variant) ? row.pending_variant : null;
  return {
    post_id: postId, agent_id: num(row.agent_id),
    agent_name: str(row.agent_name, "Agent", 200), page_id: num(row.page_id),
    content: str(row.content, "", 10000),
    content_truncated: bool(row.content_truncated),
    remix_preview: when(row.remix_preview)?.slice(0, 10000) ?? null,
    post_status: str(row.post_status, "", 50),
    published_time: when(row.published_time),
    evergreen: bool(row.evergreen),
    cooldown_days: num(row.cooldown_days, 30),
    max_recycles: num(row.max_recycles, 6),
    recycle_count: num(row.recycle_count),
    vary_caption: bool(row.vary_caption),
    last_recycled_at: when(row.last_recycled_at),
    next_eligible_at: when(row.next_eligible_at),
    status: str(row.status, "off", 50),
    href: typeof row.href === "string" && row.href.startsWith("/")
      ? row.href.slice(0, 300) : "/scheduler",
    pending_variant: variant ? {
      post_id: num(variant.post_id),
      post_status: str(variant.post_status, "", 50),
      scheduled_time: when(variant.scheduled_time),
    } : null,
  };
}

export function EvergreenPanel({ zone }: { zone: string }) {
  const [data, setData] = useState<EvergreenResponse | null>(null);
  const [dropped, setDropped] = useState(0);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState<number | "run" | "bulk" | null>(null);
  // Wave 32: search/filter/sort + bulk mark/settings + remix preview.
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sort, setSort] = useState<EvergreenSort>("due");
  const [selectedIds, setSelectedIds] = useState<Set<number>>(new Set());
  const [nowMs, setNowMs] = useState(0);
  useEffect(() => {
    const timer = window.setTimeout(() => setNowMs(Date.now()), 0);
    return () => window.clearTimeout(timer);
  }, []);
  const [bulkDraft, setBulkDraft] = useState<Draft>({
    cooldown_days: 30, max_recycles: 6, vary_caption: false,
  });

  const load = useCallback(async () => {
    try {
      const raw: unknown = await apiGetJson("/evergreen");
      // Wave 69: whole payload wrong = honest error + retry; bad
      // rows drop + count.
      if (!isRec(raw) || !Array.isArray(raw.items) || !Array.isArray(raw.candidates)) {
        throw new Error("Evergreen posts could not be loaded — try again in a moment.");
      }
      const items = cleanRows(raw.items, cleanEvergreenItem, (r) => r.post_id);
      const candidates = cleanRows(raw.candidates, cleanEvergreenItem, (r) => r.post_id);
      const next: EvergreenResponse = { items: items.rows, candidates: candidates.rows };
      setDropped(items.dropped + candidates.dropped);
      setNowMs(Date.now());
      setData(next);
      setDrafts((prev) => {
        const merged = { ...prev };
        for (const item of [...next.items, ...next.candidates]) {
          if (!merged[item.post_id]) merged[item.post_id] = draftOf(item);
        }
        return merged;
      });
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load evergreen posts.");
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  function draftError(draft: Draft): string {
    if (!Number.isInteger(draft.cooldown_days) ||
        draft.cooldown_days < 1 || draft.cooldown_days > 365) {
      return "Cooldown must be a whole number of days between 1 and 365.";
    }
    if (!Number.isInteger(draft.max_recycles) ||
        draft.max_recycles < 0 || draft.max_recycles > 100) {
      return "Max recycles must be a whole number between 0 and 100.";
    }
    return "";
  }

  async function save(item: EvergreenItem, evergreen: boolean) {
    const draft = drafts[item.post_id] ?? draftOf(item);
    const invalid = draftError(draft);
    if (invalid) { setError(invalid); return; }
    setBusyId(item.post_id);
    setError("");
    setNotice("");
    try {
      await apiPatchJson(`/evergreen/posts/${item.post_id}`, {
        evergreen,
        cooldown_days: draft.cooldown_days,
        max_recycles: draft.max_recycles,
        vary_caption: draft.vary_caption,
      });
      setNotice(
        evergreen
          ? "Marked evergreen — it will recycle after its cooldown."
          : "Evergreen turned off for that post.",
      );
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save. Try again.");
    } finally {
      setBusyId(null);
    }
  }

  async function runNow() {
    setBusyId("run");
    setError("");
    setNotice("");
    try {
      const raw: unknown = await apiPostJson("/evergreen/run", {});
      if (!isRec(raw) || !Array.isArray(raw.created_post_ids)) {
        throw new Error("Recycling could not be confirmed — check the schedule, then try again.");
      }
      const result = {
        created_post_ids: raw.created_post_ids
          .map((v) => idNum(v)).filter((v): v is number => v !== null),
        skipped: isRec(raw.skipped) ? raw.skipped : {},
      };
      const skipped = Object.entries(result.skipped)
        .map(([reason, count]) => `${num(count)} ${reason.replaceAll("_", " ")}`).join(", ");
      setNotice(
        result.created_post_ids.length
          ? `Recycled ${result.created_post_ids.length} post(s) into the schedule.${skipped ? ` Skipped: ${skipped}.` : ""}`
          : skipped ? `Nothing recycled — skipped: ${skipped}.` : "Nothing was due to recycle right now.",
      );
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Recycling failed. Try again.");
    } finally {
      setBusyId(null);
    }
  }

  async function bulkApply(evergreen: boolean) {
    const ids = [...selectedIds];
    if (!ids.length || busyId) return;
    const invalid = draftError(bulkDraft);
    if (invalid) { setError(invalid); return; }
    setBusyId("bulk"); setError(""); setNotice("");
    try {
      const data = cleanBulkResponse(
        await apiPostJson<unknown>("/evergreen/bulk", { ids, evergreen, ...bulkDraft }));
      const failed = data.results.filter((r) => !r.ok);
      setSelectedIds(new Set(failed.map((r) => r.id)));
      setNotice(
        `${evergreen ? "Marked evergreen" : "Turned off evergreen for"} ` +
        `${data.succeeded} of ${ids.length} post(s)` +
        (failed.length
          ? `; ${failed.length} could not: ${failed.map((r) => `#${r.id} ${r.error || ""}`).join(" · ")}`
          : "."));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Bulk update failed. Try again.");
    } finally {
      setBusyId(null);
    }
  }

  function controls(item: EvergreenItem) {
    const draft = drafts[item.post_id] ?? draftOf(item);
    const set = (patch: Partial<Draft>) =>
      setDrafts((prev) => ({
        ...prev,
        [item.post_id]: { ...(prev[item.post_id] ?? draft), ...patch },
      }));
    const dirty =
      draft.cooldown_days !== (item.cooldown_days || 30) ||
      draft.max_recycles !== (item.max_recycles ?? 6) ||
      draft.vary_caption !== item.vary_caption;
    const invalid = draftError(draft);
    return (
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="mb-1 block text-xs text-muted">Cooldown (days)</span>
          <input
            type="number"
            min={1}
            max={365}
            value={draft.cooldown_days}
            onChange={(e) => set({ cooldown_days: Number(e.target.value) })}
            className="min-h-11 w-24 rounded-xl border border-stroke bg-surface px-3 py-2 text-foreground"
          />
        </label>
        <label className="text-sm">
          <span className="mb-1 block text-xs text-muted">Max recycles</span>
          <input
            type="number"
            min={0}
            max={100}
            value={draft.max_recycles}
            onChange={(e) => set({ max_recycles: Number(e.target.value) })}
            className="min-h-11 w-24 rounded-xl border border-stroke bg-surface px-3 py-2 text-foreground"
          />
        </label>
        <label className="flex min-h-11 items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={draft.vary_caption}
            onChange={(e) => set({ vary_caption: e.target.checked })}
            className="h-5 w-5"
          />
          Vary caption with AI
        </label>
        {item.evergreen ? (
          <>
            <button
              type="button"
              className="action"
              disabled={busyId === item.post_id}
              onClick={() => void save(item, true)}
            >
              {dirty ? "Save settings (unsaved changes)" : "Save settings"}
            </button>
            <button
              type="button"
              className="action"
              disabled={busyId === item.post_id}
              onClick={() => void save(item, false)}
            >
              Turn off
            </button>
          </>
        ) : (
          <button
            type="button"
            className="action action-primary"
            disabled={busyId === item.post_id}
            onClick={() => void save(item, true)}
          >
            {busyId === item.post_id ? "Saving…" : "Mark evergreen"}
          </button>
        )}
        {invalid ? (
          <p className="w-full text-sm text-danger" role="alert">{invalid}</p>
        ) : dirty && item.evergreen ? (
          <p className="w-full text-xs text-warning" role="status">
            Unsaved changes — recycling still uses the saved settings until you save.
          </p>
        ) : null}
      </div>
    );
  }

  function card(item: EvergreenItem) {
    return (
      <article key={item.post_id} className="panel space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <label className="flex min-h-11 items-center gap-2 text-xs text-muted">
            <input type="checkbox" className="h-5 w-5"
              checked={selectedIds.has(item.post_id)}
              aria-label={`Select post ${item.post_id} for bulk evergreen`}
              onChange={(e) => setSelectedIds((prev) => {
                const next = new Set(prev);
                if (e.target.checked) next.add(item.post_id);
                else next.delete(item.post_id);
                return next;
              })} />
            Select
          </label>
          <div className="min-w-0 flex-1">
            <p className="line-clamp-3 break-words text-sm">{item.content}</p>
            {item.content_truncated ? (
              <p className="text-xs text-muted">Preview only — full text in Studio.</p>
            ) : null}
            <p className="mt-1 text-xs text-muted">
              {item.agent_name} · published{" "}
              {item.published_time ? formatWhen(item.published_time, zone) : "—"} ·{" "}
              <Link className="inline-block px-1 py-2.5 -my-2.5 underline" href={item.href}>
                Open in Studio
              </Link>
            </p>
          </div>
          <span className="status-pill">{STATUS_LABEL[item.status] ?? item.status}</span>
        </div>
        {item.evergreen ? (
          <p className="text-sm text-muted">
            Recycled {item.recycle_count} of {item.max_recycles} time
            {item.max_recycles === 1 ? "" : "s"}
            {item.next_eligible_at
              ? ` · next eligible ${formatWhen(item.next_eligible_at, zone)} (${relativeEligible(item.next_eligible_at, nowMs)})`
              : ""}
            {item.pending_variant
              ? ` · variant already ${item.pending_variant.post_status}${
                  item.pending_variant.scheduled_time
                    ? ` for ${formatWhen(item.pending_variant.scheduled_time, zone)}`
                    : ""
                }`
              : ""}
            {item.vary_caption ? " · AI caption variation on" : ""}
          </p>
        ) : null}
        {item.remix_preview ? (
          <details className="rounded-lg border border-stroke bg-surface px-3 py-2">
            <summary className="flex min-h-11 cursor-pointer items-center text-sm">
              Next remix preview (fallback if AI variation is unavailable)
            </summary>
            <p className="whitespace-pre-wrap break-words pb-2 text-sm text-muted">
              {item.remix_preview}
            </p>
            <p className="pb-2 text-xs text-muted">
              With AI variation on, the recycle first asks AI for a fresh
              caption; this deterministic remix is only used when that fails
              or comes back identical — it is never an exact duplicate.
            </p>
          </details>
        ) : null}
        {controls(item)}
      </article>
    );
  }

  const shownItems = useMemo(
    () => sortEvergreen(filterEvergreen(data?.items ?? [], query, statusFilter), sort),
    [data, query, statusFilter, sort]);
  const shownCandidates = useMemo(
    () => sortEvergreen(
      filterEvergreen(data?.candidates ?? [], query, statusFilter), sort),
    [data, query, statusFilter, sort]);
  const statusCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of [...(data?.items ?? []), ...(data?.candidates ?? [])]) {
      counts.set(item.status, (counts.get(item.status) ?? 0) + 1);
    }
    return counts;
  }, [data]);

  if (!data && !error) {
    return <p className="text-sm text-muted" aria-live="polite">Loading evergreen posts…</p>;
  }
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <p className="min-w-0 flex-1 text-sm text-muted">
          Evergreen is off by default. Mark a published post and it will be
          re-scheduled as a fresh variant after its cooldown, up to its cap —
          automatically on each scheduler tick. Paused agents are skipped, and
          review-mode agents get the variant as a draft to approve.
        </p>
        <button
          type="button"
          className="action"
          disabled={busyId === "run"}
          onClick={() => void runNow()}
        >
          {busyId === "run" ? "Recycling…" : "Recycle due now"}
        </button>
      </div>
      {error ? (
        <div className="panel space-y-3">
          <p role="alert" className="text-sm text-danger">{error}</p>
          <button type="button" className="action" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {dropped > 0 ? <p role="alert" className="panel text-sm text-warning">
        {droppedNote(dropped, "evergreen post")}{" "}
        <button type="button" className="underline" onClick={() => void load()}>Try again</button></p> : null}
      {data ? (
        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor="evergreen-search">Search evergreen posts</label>
          <input id="evergreen-search" type="search" value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Escape") setQuery(""); }}
            placeholder="Search by text, agent, #id…"
            className="min-h-11 w-full min-w-0 sm:w-auto sm:flex-1 rounded-lg border border-stroke bg-surface px-3 py-2 text-sm text-foreground" />
          {[["all", "All"], ...Object.entries(STATUS_LABEL)].map(([id, label]) => {
            const count = id === "all"
              ? data.items.length + data.candidates.length
              : statusCounts.get(id) ?? 0;
            return count || id === "all" ? (
              <button key={id} type="button" aria-pressed={statusFilter === id}
                onClick={() => setStatusFilter(id)}
                className={`min-h-11 rounded-full border px-3 py-1 text-xs ${statusFilter === id ? "border-[color-mix(in_srgb,var(--success)_55%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] text-foreground" : "border-stroke bg-surface text-foreground/80 hover:bg-surface-2"}`}>
                {label} ({count})
              </button>
            ) : null;
          })}
          <label className="flex min-h-11 items-center gap-2 text-sm">
            Sort
            <select value={sort} aria-label="Sort evergreen posts"
              onChange={(e) => setSort(e.target.value as EvergreenSort)}
              className="min-h-11 rounded-lg border border-stroke bg-surface px-2 py-2 text-sm text-foreground">
              <option value="due">Due first</option>
              <option value="next">Next eligible</option>
              <option value="recycles">Most recycled</option>
              <option value="newest">Newest published</option>
            </select>
          </label>
        </div>
      ) : null}
      {data && selectedIds.size ? (
        <div className="flex flex-wrap items-end gap-3 rounded-xl border border-stroke bg-surface p-3"
          aria-label="Bulk evergreen">
          <span className="text-sm" role="status">{selectedIds.size} selected</span>
          <label className="text-sm">
            <span className="mb-1 block text-xs text-muted">Cooldown (days)</span>
            <input type="number" min={1} max={365} value={bulkDraft.cooldown_days}
              onChange={(e) => setBulkDraft((d) => ({ ...d, cooldown_days: Number(e.target.value) }))}
              className="min-h-11 w-24 rounded-xl border border-stroke bg-surface px-3 py-2 text-foreground" />
          </label>
          <label className="text-sm">
            <span className="mb-1 block text-xs text-muted">Max recycles</span>
            <input type="number" min={0} max={100} value={bulkDraft.max_recycles}
              onChange={(e) => setBulkDraft((d) => ({ ...d, max_recycles: Number(e.target.value) }))}
              className="min-h-11 w-24 rounded-xl border border-stroke bg-surface px-3 py-2 text-foreground" />
          </label>
          <label className="flex min-h-11 items-center gap-2 text-sm">
            <input type="checkbox" className="h-5 w-5" checked={bulkDraft.vary_caption}
              onChange={(e) => setBulkDraft((d) => ({ ...d, vary_caption: e.target.checked }))} />
            Vary caption with AI
          </label>
          <button type="button" className="action action-primary"
            disabled={busyId === "bulk"} onClick={() => void bulkApply(true)}>
            {busyId === "bulk" ? "Applying…" : "Mark / apply to selected"}
          </button>
          <button type="button" className="action"
            disabled={busyId === "bulk"} onClick={() => void bulkApply(false)}>
            Turn off selected
          </button>
          <button type="button" className="action"
            onClick={() => setSelectedIds(new Set(
              [...shownItems, ...shownCandidates].map((i) => i.post_id)))}>
            Select all shown
          </button>
          <button type="button" className="action"
            onClick={() => setSelectedIds(new Set())}>Clear</button>
        </div>
      ) : data ? (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="action"
            onClick={() => setSelectedIds(new Set(
              [...shownItems, ...shownCandidates].map((i) => i.post_id)))}>
            Select all shown ({shownItems.length + shownCandidates.length})
          </button>
        </div>
      ) : null}
      {data ? (
        <>
          <section aria-label="Evergreen posts" className="space-y-3">
            <h2 className="text-lg font-semibold">
              Evergreen posts ({shownItems.length}
              {shownItems.length !== data.items.length ? ` of ${data.items.length}` : ""})
            </h2>
            {shownItems.length ? (
              shownItems.map(card)
            ) : (
              <p className="text-sm text-muted">
                {data.items.length
                  ? "None match this search/filter."
                  : "None yet — mark a published post below."}
              </p>
            )}
          </section>
          <section aria-label="Published posts you can mark" className="space-y-3">
            <h2 className="text-lg font-semibold">
              Recent published posts ({shownCandidates.length}
              {shownCandidates.length !== data.candidates.length
                ? ` of ${data.candidates.length}` : ""})
            </h2>
            {shownCandidates.length ? (
              shownCandidates.map(card)
            ) : (
              <p className="text-sm text-muted">
                {data.candidates.length
                  ? "None match this search/filter."
                  : "No published posts yet. Once an agent publishes, its posts can be marked evergreen here."}
              </p>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
