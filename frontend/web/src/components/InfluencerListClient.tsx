"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { CloneButton } from "@/components/CloneButton";
import { EmptyState } from "@/components/EmptyState";
import { useConfirm } from "@/components/FormKitConfirm";
import { apiPatchJson, apiPostJson } from "@/lib/api";
import { bool, cleanRows, idNum, isRec } from "@/lib/api-shape";
import { td } from "@/lib/i18n-deep";
import { useLocale } from "@/components/useLocale";
import { useUrlState, useUrlValueState, writeUrlParams } from "@/lib/url-state";

export type InfluencerSummary = {
  id: number;
  name: string;
  niche: string;
  description: string;
  pages: { id: number; platform: string }[];
  preferred_templates: string[];
  posting_frequency: number;
  status: string;
};

const FILTERS = [
  { key: "all", label: "All" },
  { key: "active", label: "Active" },
  { key: "paused", label: "Paused" },
] as const;

const SORTS = [
  { key: "name", label: "Name A–Z" },
  { key: "status", label: "Status (active first)" },
  { key: "frequency", label: "Most posts per day" },
] as const;
type InfluencerSort = (typeof SORTS)[number]["key"];

/**
 * Wave 107 influencer list speed: this was the one top list with no
 * search, filter or controls at all — pausing/starting meant Open
 * influencer (1 click) + hunting the status toggle in the editor,
 * per influencer, and finding one meant scrolling every card.
 * Now it mirrors the agents list (Wave 28/64): URL-state search +
 * status filter + sort, per-card Pause/Start, and bulk pause/start
 * for the selection. Wave 110: bulk goes through POST
 * /influencers/bulk (one commit, per-item results); if that call
 * fails wholesale (older backend, network) it falls back to the
 * Wave 107 per-item PATCHes — same target status, so re-applying
 * is idempotent — and still reports per-item results honestly
 * (failures stay selected). Single toggles keep the editor PATCH.
 * Start asks once (single or bulk) — it begins posting; pause is
 * immediate, matching the editor. Wave 110 also i18n'd every
 * control here via td() (EN inline, ES/HT in the lazy packs).
 */
export function InfluencerListClient({
  influencers,
  pageNames,
  hasPages,
}: {
  influencers: InfluencerSummary[];
  pageNames: Record<number, string>;
  hasPages: boolean;
}) {
  const [locale] = useLocale();
  const router = useRouter();
  const { ask, confirmElement } = useConfirm();
  const [query, setQuery, setQueryLocal] = useUrlValueState(
    "q", (raw) => (raw.trim() ? raw.slice(0, 120) : null), "",
    { omitWhen: "", debounceMs: 400 });
  const [filter, setFilter, setFilterLocal] = useUrlState(
    "filter", FILTERS.map((f) => f.key), "all", { omitWhen: "all" });
  const [sort, setSort, setSortLocal] = useUrlState<InfluencerSort>(
    "sort", SORTS.map((s) => s.key), "name", { omitWhen: "name" });
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  // Status shown immediately after a toggle, before router.refresh()
  // brings the server copy back; the prop wins once it agrees.
  const [statusOverride, setStatusOverride] = useState<Record<number, string>>({});
  const statusOf = (inf: InfluencerSummary) => statusOverride[inf.id] ?? inf.status;

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const rows = influencers.filter((inf) => {
      const status = statusOverride[inf.id] ?? inf.status;
      if (filter === "active" && status !== "active") return false;
      if (filter === "paused" && status === "active") return false;
      if (!q) return true;
      return [
        inf.name, inf.niche, inf.description, status,
        inf.preferred_templates.join(" "),
        inf.pages.map((p) => pageNames[p.id] ?? p.platform).join(" "),
      ].join(" ").toLowerCase().includes(q);
    });
    const byName = (a: InfluencerSummary, b: InfluencerSummary) =>
      a.name.localeCompare(b.name) || a.id - b.id;
    return rows.sort((a, b) =>
      sort === "status"
        ? Number((statusOverride[b.id] ?? b.status) === "active")
          - Number((statusOverride[a.id] ?? a.status) === "active") || byName(a, b)
        : sort === "frequency"
          ? b.posting_frequency - a.posting_frequency || byName(a, b)
          : byName(a, b));
  }, [influencers, filter, query, sort, pageNames, statusOverride]);

  const selectedVisible = visible.filter((inf) => selected.has(inf.id));
  const counts = useMemo(() => ({
    all: influencers.length,
    active: influencers.filter((inf) => (statusOverride[inf.id] ?? inf.status) === "active").length,
    paused: influencers.filter((inf) => (statusOverride[inf.id] ?? inf.status) !== "active").length,
  }), [influencers, statusOverride]);

  function toggle(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  async function applyStatus(targets: InfluencerSummary[], next: "active" | "paused") {
    if (!targets.length || busy) return;
    setBusy(true);
    setNotice("");
    setError("");
    type Outcome = { inf: InfluencerSummary; status: string };
    type Failure = { inf: InfluencerSummary; reason: unknown };
    let ok: Outcome[] = [];
    let failed: Failure[] = [];
    let dropped = 0;
    const patchEach = async () => {
      const results = await Promise.allSettled(
        targets.map(async (inf) => {
          const updated: unknown = await apiPatchJson(`/influencers/${inf.id}`, { status: next });
          // Wave 69 rule: only a real status string overrides the
          // requested one — an object status must never render.
          const status = isRec(updated) && typeof updated.status === "string"
            ? updated.status.slice(0, 50)
            : next;
          return { inf, status };
        }),
      );
      ok = results.flatMap((r) => (r.status === "fulfilled" ? [r.value] : []));
      failed = results.flatMap((r, i) =>
        r.status === "rejected" ? [{ inf: targets[i], reason: r.reason }] : []);
    };
    if (targets.length === 1) {
      await patchEach();
    } else {
      try {
        const raw: unknown = await apiPostJson("/influencers/bulk", {
          action: next === "active" ? "start" : "pause",
          influencer_ids: targets.map((inf) => inf.id),
        });
        if (!isRec(raw) || !Array.isArray(raw.results)) throw new Error("bulk-unconfirmed");
        const byId = new Map(targets.map((inf) => [inf.id, inf]));
        const cleaned = cleanRows(raw.results, (row) => {
          const rowId = idNum(row.id);
          const inf = rowId === null ? undefined : byId.get(rowId);
          return inf ? {
            inf, ok: bool(row.ok),
            status: typeof row.status === "string" ? row.status.slice(0, 50) : next,
            error: typeof row.error === "string" ? row.error.slice(0, 500) : undefined,
          } : null;
        }, (row) => row.inf.id);
        dropped = cleaned.dropped
          + Math.max(0, targets.length - cleaned.rows.length - cleaned.dropped);
        // Counts come from the rows actually reported, never trusted raw.
        ok = cleaned.rows.filter((r) => r.ok).map((r) => ({ inf: r.inf, status: r.status }));
        failed = cleaned.rows.filter((r) => !r.ok)
          .map((r) => ({ inf: r.inf, reason: new Error(r.error ?? td(locale, "failedWord", "failed")) }));
      } catch {
        // Wholesale bulk failure (older backend without the endpoint,
        // network, malformed payload): per-item PATCH fallback. The
        // target status is idempotent, so even if the bulk call had
        // applied before failing, re-applying changes nothing extra.
        dropped = 0;
        await patchEach();
      }
    }
    if (ok.length) {
      setStatusOverride((prev) => ({
        ...prev,
        ...Object.fromEntries(ok.map(({ inf, status }) => [inf.id, status])),
      }));
      setNotice((targets.length === 1
        ? next === "active"
          ? td(locale, "influencerStartedNamed", "{name} started — now running.", { name: ok[0].inf.name })
          : td(locale, "influencerPausedNamed", "{name} paused.", { name: ok[0].inf.name })
        : next === "active"
          ? td(locale, "influencersBulkStarted", "{count} influencers started.", { count: String(ok.length) })
          : td(locale, "influencersBulkPaused", "{count} influencers paused.", { count: String(ok.length) }))
        + (dropped > 0
          ? " " + td(locale, "influencersBulkDropped", "{count} results could not be shown — refresh to confirm every influencer.", { count: String(dropped) })
          : ""));
    } else if (dropped > 0 && !failed.length) {
      setError(td(locale, "influencersBulkUnconfirmed", "That bulk action could not be confirmed — refresh the list to see the current state before retrying."));
    }
    if (failed.length) {
      setError(failed.map(({ inf, reason }) =>
        `${inf.name}: ${reason instanceof Error ? reason.message : td(locale, "failedWord", "failed")}`).join(" · "));
    }
    // Failures stay selected so a retry is one click, not a re-pick.
    setSelected(new Set(failed.map(({ inf }) => inf.id)));
    setBusy(false);
    router.refresh();
  }

  function requestStatus(targets: InfluencerSummary[], next: "active" | "paused") {
    if (next === "paused") {
      void applyStatus(targets, next);
      return;
    }
    ask({
      title: targets.length === 1
        ? td(locale, "startInfluencerQ", "Start {name}?", { name: targets[0].name })
        : td(locale, "startInfluencersQ", "Start {count} influencers?", { count: String(targets.length) }),
      body: td(locale, "startInfluencerBody", "They will create and post on their schedules using their pages, templates and daily limits."),
      confirmLabel: targets.length === 1
        ? td(locale, "startInfluencer", "Start influencer")
        : td(locale, "startSelected", "Start selected"),
      onConfirm: () => void applyStatus(targets, next),
    });
  }

  if (!influencers.length) {
    return (
      <EmptyState
        icon="influencer"
        title={td(locale, "noInfluencersYet", "No influencers yet")}
        message={td(locale, "noInfluencersBody", "An influencer is a persona with its own niche that feeds the Pages you pick. Connect a Page, then create your first one.")}
        ctaHref={hasPages ? "/influencers/new" : "/pages/connect"}
        ctaLabel={hasPages ? td(locale, "createInfluencer", "Create influencer") : td(locale, "connectAPage", "Connect a Page")}
      />
    );
  }

  const showControls = influencers.length > 1;

  return (
    <div className="space-y-4">
      {confirmElement}
      {showControls ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <label className="min-w-0 basis-full text-sm sm:basis-auto sm:flex-1 sm:max-w-xs">
              <span className="sr-only">{td(locale, "searchInfluencers", "Search influencers")}</span>
              <input className="field" type="search" value={query} placeholder={td(locale, "searchInfluencersPh", "Search influencers… (Esc clears)")}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Escape") setQuery("", { immediate: true }); }} />
            </label>
            <div role="group" aria-label={td(locale, "filterInfluencersStatus", "Filter influencers by status")} className="flex flex-wrap gap-1">
              {FILTERS.map((f) => (
                <button key={f.key} type="button" aria-pressed={filter === f.key}
                  className={`action min-h-11 ${filter === f.key ? "action-primary" : ""}`}
                  onClick={() => setFilter(f.key)}>
                  {f.key === "all" ? td(locale, "filterAll", "All") : f.key === "active" ? td(locale, "filterActive", "Active") : td(locale, "filterPaused", "Paused")} ({counts[f.key]})
                </button>
              ))}
            </div>
            <label className="text-sm">
              <span className="sr-only">{td(locale, "sortInfluencers", "Sort influencers")}</span>
              <select className="field min-h-11" value={sort} aria-label={td(locale, "sortInfluencers", "Sort influencers")}
                onChange={(e) => setSort(e.target.value as InfluencerSort)}>
                {SORTS.map((s) => <option key={s.key} value={s.key}>{s.key === "name" ? td(locale, "sortName", "Name A–Z") : s.key === "status" ? td(locale, "sortStatus", "Status (active first)") : td(locale, "sortFrequency", "Most posts per day")}</option>)}
              </select>
            </label>
          </div>
          <div className="panel flex flex-wrap items-center gap-2" aria-label={td(locale, "bulkInfluencerActions", "Bulk influencer actions")}>
            <span className="text-sm text-muted" role="status">
              {td(locale, "shownSelected", "{selected} of {shown} shown selected", { selected: String(selectedVisible.length), shown: String(visible.length) })}
            </span>
            <button type="button" className="action min-h-11" disabled={busy || !visible.length}
              onClick={() => setSelected(new Set(visible.map((inf) => inf.id)))}>
              {td(locale, "selectAllShown", "Select all shown")}
            </button>
            <button type="button" className="action min-h-11" disabled={busy || !selected.size}
              onClick={() => setSelected(new Set())}>
              {td(locale, "clearWord", "Clear")}
            </button>
            <span className="flex flex-wrap gap-2 sm:ml-auto">
              <button type="button" className="action min-h-11" disabled={busy || !selectedVisible.length}
                onClick={() => requestStatus(selectedVisible, "paused")}>
                {busy ? td(locale, "working", "Working…") : td(locale, "pauseSelected", "Pause selected")}
              </button>
              <button type="button" className="action action-primary min-h-11" disabled={busy || !selectedVisible.length}
                onClick={() => requestStatus(selectedVisible, "active")}>
                {td(locale, "startSelected", "Start selected")}
              </button>
            </span>
          </div>
        </>
      ) : null}
      {notice ? <p role="status" className="text-sm text-success">{notice}</p> : null}
      {error ? <p role="alert" className="break-words text-sm text-danger">{error}</p> : null}

      {visible.length ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {visible.map((inf) => {
            const status = statusOf(inf);
            return (
              <article className="panel space-y-4" key={inf.id}>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="flex min-w-0 items-start gap-3">
                    {showControls ? (
                      <label className="flex min-h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center">
                        <input type="checkbox" className="h-5 w-5 shrink-0"
                          checked={selected.has(inf.id)} onChange={() => toggle(inf.id)}
                          aria-label={td(locale, "selectInfluencerBulk", "Select {name} for bulk actions", { name: inf.name })} />
                      </label>
                    ) : null}
                    <div className="min-w-0">
                      <h2 className="break-words text-lg font-semibold">{inf.name}</h2>
                      <p className="mt-1 text-sm text-muted">
                        {inf.niche ? td(locale, "nicheValue", "Niche: {niche}", { niche: inf.niche }) : td(locale, "noNicheYet", "No niche set yet")}
                      </p>
                    </div>
                  </div>
                  <span className="status-pill capitalize">{status === "active" ? td(locale, "filterActive", "Active") : status === "paused" ? td(locale, "filterPaused", "Paused") : status}</span>
                </div>
                <p className="break-words text-sm text-foreground/70">{inf.description}</p>
                <dl className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <dt className="text-xs text-muted">{td(locale, "feedsWord", "Feeds")}</dt>
                    <dd>
                      {inf.pages.length
                        ? inf.pages.map((p) => pageNames[p.id] || `${p.platform} #${p.id}`).join(", ")
                        : td(locale, "noPagesSelected", "No pages selected")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">{td(locale, "postingWord", "Posting")}</dt>
                    <dd>{td(locale, "perDay", "{count} per day", { count: String(inf.posting_frequency) })}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">{td(locale, "templatesWord", "Templates")}</dt>
                    <dd>{inf.preferred_templates.length ? inf.preferred_templates.join(", ") : td(locale, "defaultsWord", "Defaults")}</dd>
                  </div>
                </dl>
                <span className="flex flex-wrap gap-2">
                  <button type="button" className="action min-h-11" disabled={busy}
                    onClick={() => requestStatus([inf], status === "active" ? "paused" : "active")}>
                    {status === "active" ? td(locale, "pauseWord", "Pause") : td(locale, "startWord", "Start")}
                  </button>
                  <Link className="action" href={`/influencers/${inf.id}`}>
                    {td(locale, "openInfluencer", "Open influencer")}
                  </Link>
                  <CloneButton kind="influencers" id={inf.id} name={inf.name} />
                </span>
              </article>
            );
          })}
        </div>
      ) : (
        <EmptyState compact icon="influencer" title={td(locale, "noInfluencersMatch", "No influencers match")}
          message={td(locale, "noInfluencersMatchBody", "Try a different search or status filter.")}
          ctaLabel={td(locale, "showAllInfluencers", "Show all influencers")}
          ctaOnClick={() => {
            setQueryLocal(""); setFilterLocal("all"); setSortLocal("name");
            writeUrlParams({ q: null, filter: null, sort: null });
          }} />
      )}
    </div>
  );
}
