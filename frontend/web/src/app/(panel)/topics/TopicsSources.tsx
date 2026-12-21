"use client";

/**
 * Wave 71: the Sources tab is extracted from topicsClient and
 * lazy-loaded — SectionTabs does not render unvisited tabs, so this
 * chunk loads on first visit to Sources instead of riding in the
 * /topics sync chunk. Props are the exact state/handlers the inline
 * tab used; behaviour unchanged.
 */
import {
  FEED_STATE_LABELS, feedState, feedStateHint, feedStateLabel,
  relativeAge, type FeedState,
} from "@/lib/topic-ux";
import { useLocale } from "@/components/useLocale";

export type TopicSource = { id: number; agent_id: number; kind: string; config: Record<string, unknown>; enabled: boolean; created_at: string; last_success_at?: string | null; last_error?: string | null; consecutive_failures?: number; next_retry_at?: string | null };
export type SourceHealth = { source_id: number; state: FeedState; topic_count: number; new_topic_count: number };

export function TopicsSources({
  sources, visibleSources, health, healthSummary, sourceFilter, onSourceFilter,
  sourceQuery, onSourceQuery, selectedSources, onSelectedSources,
  onToggleSelectedSource, selectedSourceCount, busyAction, loading, agentId,
  onRefresh, onSourceBulkAction, onToggleSource, onDeleteSource, onNotice, onErr,
}: {
  sources: TopicSource[];
  visibleSources: TopicSource[];
  health: Record<number, SourceHealth>;
  healthSummary: Record<FeedState | "total", number>;
  sourceFilter: FeedState | "";
  onSourceFilter: (value: FeedState | "") => void;
  sourceQuery: string;
  onSourceQuery: (value: string) => void;
  selectedSources: Record<number, boolean>;
  onSelectedSources: (value: Record<number, boolean>) => void;
  onToggleSelectedSource: (id: number) => void;
  selectedSourceCount: number;
  busyAction: string;
  loading: boolean;
  agentId: string;
  onRefresh: () => void;
  onSourceBulkAction: (action: "retry" | "enable" | "disable" | "delete", ids?: number[]) => void;
  onToggleSource: (source: TopicSource) => void;
  onDeleteSource: (id: number) => void;
  onNotice: (value: string) => void;
  onErr: (value: string) => void;
}) {
  // Wave 96: health badges/filters follow the UI language (the rest
  // of this tab body is still English, like the other Topics tabs).
  const [locale] = useLocale();
  const allLabel = locale === "es" ? "Todos" : locale === "ht" ? "Tout" : "All";
  const ghostBtn = "min-h-11 rounded-lg border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60";
  const chipCls = (active: boolean) =>
    `min-h-11 rounded-full border px-3 py-1 text-xs ${active ? "border-stroke-2 bg-surface-2 text-foreground" : "border-stroke bg-surface text-muted"}`;
  return (
<div className="rounded-xl border border-stroke bg-inset p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs text-muted">Sources ({sources.length})</div>
              <button
                type="button"
                onClick={onRefresh}
                disabled={loading || !agentId}
                className="min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
              >
                Refresh
              </button>
            </div>
            {sources.length ? (
              <div className="mt-2 flex flex-wrap gap-1.5" role="group" aria-label="Filter sources by health">
                <button type="button" aria-pressed={!sourceFilter}
                  onClick={() => onSourceFilter("")}
                  className={chipCls(!sourceFilter)}>
                  {allLabel} ({healthSummary.total})
                </button>
                {(Object.keys(FEED_STATE_LABELS) as FeedState[])
                  .filter((state) => healthSummary[state] > 0)
                  .map((state) => (
                    <button key={state} type="button" aria-pressed={sourceFilter === state}
                      onClick={() => onSourceFilter(sourceFilter === state ? "" : state)}
                      className={chipCls(sourceFilter === state)}>
                      {feedStateLabel(state, locale)} ({healthSummary[state]})
                    </button>
                  ))}
              </div>
            ) : null}
            {sources.length > 3 ? (
              <input type="search" value={sourceQuery} aria-label="Search sources"
                placeholder="Search feed URL… (Esc clears)"
                onChange={(e) => onSourceQuery(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Escape") onSourceQuery(""); }}
                className="mt-2 min-h-11 w-full rounded-lg border border-stroke bg-inset-2 px-3 py-1 text-xs text-foreground" />
            ) : null}
            {sources.length ? (
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button type="button" className={ghostBtn}
                  disabled={!visibleSources.length}
                  onClick={() => onSelectedSources(Object.fromEntries(visibleSources.map((src) => [src.id, true])))}>
                  Select shown ({visibleSources.length})
                </button>
                {selectedSourceCount ? (
                  <>
                    <span className="text-xs text-muted" role="status">{selectedSourceCount} selected</span>
                    {(["retry", "enable", "disable", "delete"] as const).map((action) => (
                      <button key={action} type="button"
                        disabled={Boolean(busyAction)}
                        onClick={() => onSourceBulkAction(action)}
                        className={`${ghostBtn} capitalize`}>
                        {busyAction === `sources-${action}` ? "Working…" : action === "retry" ? "Retry now" : action}
                      </button>
                    ))}
                    <button type="button" className="min-h-11 rounded-lg px-2 py-1 text-xs text-muted underline"
                      onClick={() => onSelectedSources({})}>Clear</button>
                  </>
                ) : null}
              </div>
            ) : null}
            {visibleSources.length ? (
              <div className="mt-2 space-y-2">
                {visibleSources.map((s) => {
                  const url = String((s.config || {})["url"] || "");
                  const state = feedState(s);
                  const hint = feedStateHint(state, locale);
                  return (
                    <div
                      key={s.id}
                      className="rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-xs text-foreground/75"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 flex-1 basis-48">
                          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-2">
                            <label className="-my-3 flex min-h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center">
                              <input type="checkbox"
                                aria-label={`Select source ${url || s.id}`}
                                checked={Boolean(selectedSources[s.id])}
                                onChange={() => onToggleSelectedSource(s.id)} />
                            </label>
                            <span>#{s.id} · {s.kind}</span>
                            <span className={state === "healthy" ? "text-success" : state === "failing" ? "text-danger" : state === "seed" ? "text-muted" : "text-warning"}>
                              {feedStateLabel(state, locale)}
                            </span>
                            {health[s.id] ? (
                              <span>{health[s.id].topic_count} topics ({health[s.id].new_topic_count} new)</span>
                            ) : null}
                          </div>
                          {url ? (
                            <div className="mt-1 truncate font-mono text-xs text-muted-2">
                              {url}
                            </div>
                          ) : state === "seed" ? null : (
                            <div className="mt-1 text-xs text-muted">No URL</div>
                          )}
                          {hint ? <div className="mt-1 text-xs text-muted">{hint}</div> : null}
                          {s.last_error ? <div className="mt-1 text-xs text-danger">{s.last_error}{s.consecutive_failures ? ` (${s.consecutive_failures} failed attempt${s.consecutive_failures === 1 ? "" : "s"})` : ""}</div> : null}
                          {!s.enabled && s.consecutive_failures ? <div className="mt-1 text-xs text-warning">Auto-disabled after repeated failures. Re-enable to retry.</div> : null}
                          {s.enabled && s.next_retry_at ? <div className="mt-1 text-xs text-muted-2">Next automatic retry: {new Date(s.next_retry_at).toLocaleString()}</div> : null}
                          {state === "seed" ? null : (
                            <div className="mt-1 text-xs text-muted-2">Last fetched: {relativeAge(s.last_success_at)}{s.last_success_at ? ` (${new Date(s.last_success_at).toLocaleString()})` : ""}</div>
                          )}
                        </div>
                        {s.kind === "rss" ? (
                          <button type="button" onClick={() => onSourceBulkAction("retry", [s.id])}
                            disabled={Boolean(busyAction) || !agentId}
                            className="min-h-11 shrink-0 rounded-lg border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-3 py-2 text-xs text-success disabled:opacity-60">
                            {busyAction === "sources-retry" ? "Fetching…" : "Retry now"}
                          </button>
                        ) : null}
                        {url ? (
                          <button type="button"
                            onClick={() => { void navigator.clipboard?.writeText(url).then(() => onNotice("Feed URL copied.")).catch(() => onErr("Copy failed — select the URL manually.")); }}
                            className={`shrink-0 ${ghostBtn}`}>
                            Copy URL
                          </button>
                        ) : null}
                        <button type="button" onClick={() => onToggleSource(s)} disabled={loading || !agentId} className={`shrink-0 ${ghostBtn}`}>{s.enabled ? "Disable" : "Enable"}</button>
                        <button
                          type="button"
                          onClick={() => onDeleteSource(s.id)}
                          disabled={loading || !agentId}
                          className="shrink-0 rounded-lg border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] px-2 py-1 text-xs text-danger hover:bg-[color-mix(in_srgb,var(--danger)_14%,transparent)] disabled:opacity-60"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="mt-2 text-xs text-muted">
                {sources.length
                  ? <>No sources match this health filter/search. <button type="button" className="min-h-11 underline" onClick={() => { onSourceFilter(""); onSourceQuery(""); }}>Show all</button></>
                  : "No sources yet. Add an RSS feed above."}
              </div>
            )}
          </div>
  );
}
