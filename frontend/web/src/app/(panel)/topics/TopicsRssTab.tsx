"use client";

import type { Dispatch, SetStateAction } from "react";
import { DraftBanner, FieldError, type useAutosaveDraft } from "@/components/FormKit";
import { looksLikeOpml, parseOpmlUrls } from "@/lib/topic-ux";

/**
 * Wave 113: the RSS-feeds tab of /topics, split out of topicsClient
 * and lazy-loaded on first visit to the tab (SectionTabs does not
 * render unvisited tabs; ssr:false in topicsClient). State and the
 * add/ingest/import/export actions stay in topicsClient — this is
 * the same JSX with plain props, so behaviour is unchanged.
 */
export type RssBulkResult = { input_url: string; status: "created" | "duplicate" | "error"; url?: string | null; source_id?: number | null; error?: string | null };
export type RssIngestResult = { source_id: number; url: string; ok: boolean; inserted: number; error?: string | null };

export function TopicsRssTab({ rssUrl, setRssUrl, rssDraft, rssValid, rssInvalid,
  addRss, ingestRss, importOpmlText, exportOpml, hasRssSources,
  loading, agentId, busyAction, rssResults, ingestResults }: {
  rssUrl: string;
  setRssUrl: Dispatch<SetStateAction<string>>;
  rssDraft: ReturnType<typeof useAutosaveDraft>;
  rssValid: string[];
  rssInvalid: { line: number; value: string; error: string }[];
  addRss: () => Promise<void>;
  ingestRss: () => Promise<void>;
  importOpmlText: (text: string) => Promise<void>;
  exportOpml: () => Promise<void>;
  hasRssSources: boolean;
  loading: boolean;
  agentId: string;
  busyAction: string;
  rssResults: RssBulkResult[];
  ingestResults: RssIngestResult[];
}) {
  return (
    <div className="rounded-xl border border-stroke bg-inset p-3">
      <div className="text-xs text-muted">RSS feed URLs — paste as many as you like, one per line</div>
      {rssDraft.restored && !rssUrl ? (
        <div className="mt-2"><DraftBanner
          onRestore={() => { setRssUrl(rssDraft.restored ?? ""); rssDraft.dismissRestored(); }}
          onDiscard={rssDraft.clearDraft} /></div>
      ) : null}
      <textarea
        aria-label="RSS feed URLs (one per line)"
        placeholder={"https://example.com/feed.xml\nhttps://news.example.org/rss\nanother-site.com/atom.xml"}
        value={rssUrl}
        onChange={(e) => setRssUrl(e.target.value)}
        onKeyDown={(e) => {
          if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && rssValid.length) { e.preventDefault(); void addRss(); }
          else if (e.key === "Escape") e.currentTarget.blur();
        }}
        aria-invalid={rssInvalid.length > 0}
        aria-describedby={rssInvalid.length ? "rss-invalid" : undefined}
        rows={6}
        spellCheck={false}
        className="mt-2 w-full resize-y rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-xs text-foreground outline-none focus:border-stroke-2"
      />
      {rssInvalid.length ? (
        <div id="rss-invalid" className="mt-1 space-y-0.5">
          {rssInvalid.slice(0, 5).map((bad) => (
            <FieldError key={bad.line} id={`rss-bad-${bad.line}`}
              error={`Line ${bad.line}: “${bad.value.slice(0, 50)}” — ${bad.error} It will be skipped.`} />
          ))}
          {rssInvalid.length > 5 ? <p className="text-xs text-danger">…and {rssInvalid.length - 5} more invalid line(s), also skipped.</p> : null}
        </div>
      ) : null}
      <p className="mt-1 text-xs text-muted">
        {rssValid.length ? `${rssValid.length} feed${rssValid.length === 1 ? "" : "s"} ready. ` : ""}
        Duplicates are skipped automatically. A site URL without a feed path is
        found automatically when topics are fetched.
      </p>
      <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
        <button
          type="button"
          onClick={addRss}
          disabled={loading || !agentId || (!rssValid.length && !looksLikeOpml(rssUrl))}
          className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium text-foreground/85 hover:bg-surface-2 disabled:opacity-60"
        >
          {loading || busyAction === "opml" ? "Adding…" : looksLikeOpml(rssUrl) ? `Import ${parseOpmlUrls(rssUrl).length} feeds from OPML` : `Add ${rssValid.length || ""} RSS source${rssValid.length === 1 ? "" : "s"}`.trim()}
        </button>
        <button
          type="button"
          onClick={ingestRss}
          disabled={loading || !agentId}
          className="min-h-11 rounded-xl border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-4 py-2 text-sm font-medium text-success hover:bg-[color-mix(in_srgb,var(--success)_15%,transparent)] disabled:opacity-60"
        >
          Fetch topics now
        </button>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <label className="min-h-11 cursor-pointer rounded-lg border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2">
          Import OPML file
          <input type="file" accept=".opml,.xml,text/xml" className="sr-only"
            aria-label="Import OPML file"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void file.text().then((text) => importOpmlText(text));
              e.target.value = "";
            }} />
        </label>
        <button type="button" onClick={() => void exportOpml()}
          disabled={!hasRssSources}
          className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60">
          Export feeds (OPML)
        </button>
        <span className="text-xs text-muted">…or paste OPML above — it is detected automatically.</span>
      </div>
      {rssResults.length ? (
        <ul className="mt-3 space-y-1" aria-label="RSS add results">
          {rssResults.map((r, i) => (
            <li key={`${r.input_url}-${i}`} className="rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-xs">
              <span className={r.status === "created" ? "text-success" : r.status === "duplicate" ? "text-warning" : "text-danger"}>
                {r.status === "created" ? "Added" : r.status === "duplicate" ? "Already added" : "Not added"}
              </span>{" "}
              <span className="break-all font-mono text-foreground/75">{r.url || r.input_url}</span>
              {r.status === "error" && r.error ? (
                <span className="block text-danger">{r.error}</span>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
      {ingestResults.length ? (
        <ul className="mt-3 space-y-1" aria-label="Feed results">
          {ingestResults.map((r) => (
            <li key={r.source_id} className="rounded-lg border border-stroke bg-inset-2 px-2 py-1.5 text-xs">
              <span className={r.ok ? "text-success" : "text-danger"}>
                {r.ok ? `+${r.inserted} topics` : "Failed"}
              </span>{" "}
              <span className="break-all font-mono text-foreground/75">{r.url}</span>
              {!r.ok && r.error ? <span className="block text-danger">{r.error}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
