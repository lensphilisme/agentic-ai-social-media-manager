"use client";

/**
 * Wave 71: the trends panel is extracted from topicsClient and
 * lazy-loaded (next/dynamic in the client) — it sits below the
 * sources column on mobile and is secondary to the topic list, so
 * its JSX no longer rides in the /topics sync chunk. Props are the
 * exact state/handlers the inline section used; behaviour unchanged.
 */
import { relativeAge } from "@/lib/topic-ux";

export type TrendCluster = {
  keywords: string[];
  topic_count: number;
  source_count: number;
  trend_score: number;
  newest_at: string | null;
  sample_titles: string[];
};

export function TopicsTrends({
  trends,
  trendWindow,
  onTrendWindow,
  onRefresh,
  trendsLoading,
  trendErr,
  agentId,
  busyAction,
  onKeyword,
  onAdd,
}: {
  trends: TrendCluster[];
  trendWindow: number;
  onTrendWindow: (days: number) => void;
  onRefresh: () => void;
  trendsLoading: boolean;
  trendErr: string;
  agentId: string;
  busyAction: string;
  onKeyword: (keyword: string) => void;
  onAdd: (cluster: TrendCluster) => void;
}) {
  return (
    <section className="rounded-2xl border border-stroke bg-surface p-5" aria-label="Trending in your topics">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-medium text-foreground/85">Trending in your topics</h2>
        <div className="flex items-center gap-2">
          <label className="text-xs text-muted">
            Window
            <select aria-label="Trend window" value={trendWindow}
              onChange={(e) => onTrendWindow(Number(e.target.value))}
              className="ml-1 min-h-11 rounded-lg border border-stroke bg-inset px-2 py-1 text-xs text-foreground">
              <option value={7}>7 days</option>
              <option value={30}>30 days</option>
              <option value={90}>90 days</option>
            </select>
          </label>
          <button type="button" onClick={onRefresh} disabled={trendsLoading || !agentId}
            className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 disabled:opacity-60">
            {trendsLoading ? "Loading…" : "Refresh trends"}
          </button>
        </div>
      </div>
      <p className="mt-1 text-xs text-muted">
        Keyword clusters from topics this agent already collected — nothing is fetched.
        Tap a keyword to filter the list below.
      </p>
      {trendErr ? <p role="alert" className="mt-2 text-sm text-danger">{trendErr}</p> : null}
      {trends.length ? (
        <ul className="mt-3 space-y-2">
          {trends.map((cluster, index) => (
            <li key={`${cluster.keywords.join("-")}-${index}`}
              className="rounded-xl border border-stroke bg-inset p-3">
              <div className="flex flex-wrap items-center gap-1.5">
                {cluster.keywords.map((keyword) => (
                  <button key={keyword} type="button"
                    onClick={() => onKeyword(keyword)}
                    className="min-h-11 rounded-full border border-stroke bg-surface px-3 py-1 text-xs text-foreground/80 hover:bg-surface-2">
                    {keyword}
                  </button>
                ))}
                <span className="text-xs text-muted">
                  {cluster.topic_count} topics · {cluster.source_count} source{cluster.source_count === 1 ? "" : "s"}
                  {cluster.newest_at ? ` · newest ${relativeAge(cluster.newest_at)}` : ""}
                </span>
              </div>
              {cluster.sample_titles[0] ? (
                <p className="mt-1 break-words text-sm text-foreground/80">{cluster.sample_titles[0]}</p>
              ) : null}
              <button type="button" disabled={Boolean(busyAction) || !agentId}
                onClick={() => onAdd(cluster)}
                className="mt-2 min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 disabled:opacity-60">
                Add as topic
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-sm text-muted" role="status">
          {trendsLoading ? "Looking for trends…" : trendErr
            ? "Trends are unavailable right now."
            : agentId
              ? "No trend clusters yet — fetch RSS topics or add starter topics, then refresh."
              : "Create an agent first to see its trends."}
        </p>
      )}
    </section>
  );
}
