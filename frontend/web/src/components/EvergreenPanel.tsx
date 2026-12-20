"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import type { EvergreenItem, EvergreenResponse } from "@/lib/wave4";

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
export function EvergreenPanel({ zone }: { zone: string }) {
  const [data, setData] = useState<EvergreenResponse | null>(null);
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState<number | "run" | null>(null);

  const load = useCallback(async () => {
    try {
      const next = await apiGetJson<EvergreenResponse>("/evergreen");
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

  async function save(item: EvergreenItem, evergreen: boolean) {
    const draft = drafts[item.post_id] ?? draftOf(item);
    setBusyId(item.post_id);
    setError("");
    setNotice("");
    try {
      await apiPatchJson(`/evergreen/posts/${item.post_id}`, {
        evergreen,
        cooldown_days: Math.min(365, Math.max(1, draft.cooldown_days || 30)),
        max_recycles: Math.min(100, Math.max(0, draft.max_recycles ?? 6)),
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
      const result = await apiPostJson<{ created_post_ids: number[]; skipped?: Record<string, number> }>(
        "/evergreen/run",
        {},
      );
      const skipped = Object.entries(result.skipped || {}).map(([reason, count]) => `${count} ${reason.replaceAll("_", " ")}`).join(", ");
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

  function controls(item: EvergreenItem) {
    const draft = drafts[item.post_id] ?? draftOf(item);
    const set = (patch: Partial<Draft>) =>
      setDrafts((prev) => ({
        ...prev,
        [item.post_id]: { ...(prev[item.post_id] ?? draft), ...patch },
      }));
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
              Save settings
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
      </div>
    );
  }

  function card(item: EvergreenItem) {
    return (
      <article key={item.post_id} className="panel space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="break-words text-sm">{item.content}</p>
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
              ? ` · next eligible ${formatWhen(item.next_eligible_at, zone)}`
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
        {controls(item)}
      </article>
    );
  }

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
      {data ? (
        <>
          <section aria-label="Evergreen posts" className="space-y-3">
            <h2 className="text-lg font-semibold">
              Evergreen posts ({data.items.length})
            </h2>
            {data.items.length ? (
              data.items.map(card)
            ) : (
              <p className="text-sm text-muted">
                None yet — mark a published post below.
              </p>
            )}
          </section>
          <section aria-label="Published posts you can mark" className="space-y-3">
            <h2 className="text-lg font-semibold">Recent published posts</h2>
            {data.candidates.length ? (
              data.candidates.map(card)
            ) : (
              <p className="text-sm text-muted">
                No published posts yet. Once an agent publishes, its posts can
                be marked evergreen here.
              </p>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
