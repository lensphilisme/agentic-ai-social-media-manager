"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { SectionTabs } from "@/components/SectionTabs";

type AgentRow = { id: number; name: string; page_id: number };
type TopicSource = { id: number; agent_id: number; kind: string; config: Record<string, unknown>; enabled: boolean; created_at: string; last_success_at?: string | null; last_error?: string | null; consecutive_failures?: number; next_retry_at?: string | null };
type Topic = { id: number; agent_id: number; title: string; url?: string | null; status: string; published_at?: string | null; created_at: string };
type RssBulkResult = { input_url: string; status: "created" | "duplicate" | "error"; url?: string | null; source_id?: number | null; error?: string | null };
type RssIngestResult = { source_id: number; url: string; ok: boolean; inserted: number; error?: string | null };

export function TopicsClient() {
  const userId = Number(process.env.NEXT_PUBLIC_DEMO_USER_ID || 1);

  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [agentId, setAgentId] = useState<string>("");

  const [sources, setSources] = useState<TopicSource[]>([]);
  const [topics, setTopics] = useState<Topic[]>([]);
  const [selected, setSelected] = useState<Record<number, boolean>>({});

  const [rssUrl, setRssUrl] = useState("");
  const [rssResults, setRssResults] = useState<RssBulkResult[]>([]);
  const [ingestResults, setIngestResults] = useState<RssIngestResult[]>([]);
  const [seedText, setSeedText] = useState("");

  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const selectedAgent = useMemo(() => {
    const id = Number(agentId);
    return agents.find((a) => a.id === id) || null;
  }, [agents, agentId]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const list = await apiGetJson<AgentRow[]>(`/agents?user_id=${userId}`);
        if (cancelled) return;
        setAgents(list);
        if (list[0]) setAgentId(String(list[0].id));
      } catch {
        if (cancelled) return;
        setAgents([]);
        setAgentId("");
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    if (!agentId) return;
    setLoading(true);
    setErr(null);
    try {
      const [s, t] = await Promise.all([
        apiGetJson<TopicSource[]>(`/topics/sources?agent_id=${agentId}`, { signal }),
        apiGetJson<Topic[]>(`/topics?agent_id=${agentId}&limit=120`, { signal }),
      ]);
      if (signal?.aborted) return;
      setSources(s);
      setTopics(t);
    } catch (e: unknown) {
      if (signal?.aborted) return;
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to load topics");
      setSources([]);
      setTopics([]);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [agentId]);

  useEffect(() => {
    const request = new AbortController();
    const kickoff = window.setTimeout(() => void refresh(request.signal), 0);
    return () => {
      window.clearTimeout(kickoff);
      request.abort();
    };
  }, [refresh]);

  const visibleTopics = useMemo(() => topics.slice(0, 120), [topics]);
  const selectedCount = useMemo(
    () => Object.values(selected).filter(Boolean).length,
    [selected],
  );

  function clearSelection() {
    setSelected({});
  }

  function toggleOne(id: number) {
    setSelected((s) => ({ ...s, [id]: !s[id] }));
  }

  function selectAllVisible() {
    setSelected(() => Object.fromEntries(visibleTopics.map((t) => [t.id, true])));
  }

  async function deleteOne(id: number) {
    if (!agentId) return;
    if (!confirm("Delete this topic?")) return;
    setLoading(true);
    setErr(null);
    try {
      await apiDeleteJson(`/topics/${id}?agent_id=${agentId}`);
      setSelected((s) => {
        const next = { ...s };
        delete next[id];
        return next;
      });
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to delete topic");
    } finally {
      setLoading(false);
    }
  }

  async function deleteSelected() {
    if (!agentId) return;
    const ids = Object.entries(selected)
      .filter(([, v]) => Boolean(v))
      .map(([k]) => Number(k))
      .filter((n) => Number.isFinite(n) && n > 0);
    if (!ids.length) return;
    if (!confirm(`Delete ${ids.length} selected topic(s)?`)) return;

    setLoading(true);
    setErr(null);
    try {
      await apiPostJson("/topics/bulk-delete", { agent_id: Number(agentId), topic_ids: ids });
      clearSelection();
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to bulk delete topics");
    } finally {
      setLoading(false);
    }
  }

  const rssLines = rssUrl.split(/[\n,;]+/).map((x) => x.trim()).filter(Boolean);

  async function addRss() {
    if (!agentId || !rssLines.length) return;
    setLoading(true);
    setErr(null);
    setRssResults([]);
    try {
      // Chunked to the API's per-request cap; every line gets its own
      // created / duplicate / error result — one bad line blocks nothing.
      const all: RssBulkResult[] = [];
      for (let i = 0; i < rssLines.length; i += 100) {
        const res = await apiPostJson<{ results: RssBulkResult[] }>("/topics/sources/bulk", {
          agent_id: Number(agentId),
          urls: rssLines.slice(i, i + 100),
          enabled: true,
        });
        all.push(...(res.results || []));
      }
      setRssResults(all);
      // Keep only the lines that still need fixing; added/duplicate
      // lines are done and clear out of the box.
      const failed = all.filter((r) => r.status === "error").map((r) => r.input_url);
      setRssUrl(failed.join("\n"));
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to add RSS sources");
    } finally {
      setLoading(false);
    }
  }

  async function deleteSource(sourceId: number) {
    if (!agentId) return;
    if (!confirm("Delete this source? Topics already collected from it will remain.")) return;
    setLoading(true);
    setErr(null);
    try {
      await apiDeleteJson(`/topics/sources/${sourceId}?agent_id=${agentId}`);
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Failed to delete source");
    } finally {
      setLoading(false);
    }
  }

  async function toggleSource(source: TopicSource) {
    if (!agentId) return;
    setLoading(true); setErr(null);
    try {
      await apiPatchJson(`/topics/sources/${source.id}?agent_id=${agentId}`, { enabled: !source.enabled });
      await refresh();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "Failed to update source");
    } finally { setLoading(false); }
  }

  async function seedTopics() {
    if (!agentId) return;
    setLoading(true);
    setErr(null);
    try {
      const items = seedText
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      await apiPostJson("/topics/seed", { agent_id: Number(agentId), topics: items });
      setSeedText("");
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Those starter topics could not be saved. Try again.");
    } finally {
      setLoading(false);
    }
  }

  async function ingestRss() {
    if (!agentId) return;
    setLoading(true);
    setErr(null);
    setIngestResults([]);
    try {
      const res = await apiPostJson<{ results?: RssIngestResult[] }>(
        `/topics/ingest/rss?agent_id=${agentId}`, {});
      setIngestResults(res.results || []);
      await refresh();
    } catch (e: unknown) {
      const msg =
        e && typeof e === "object" && "message" in e
          ? String((e as { message: unknown }).message)
          : null;
      setErr(msg || "Those feeds could not be read. Check the addresses and try again.");
    } finally {
      setLoading(false);
    }
  }

  const newCount = topics.filter((t) => t.status === "new").length;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[420px_1fr]">
      <div className="rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">Topic Sources</div>

        <div className="mt-4 space-y-3">
          <label className="block text-xs text-muted">
            Agent
            <select
              value={agentId}
              onChange={(e) => { setAgentId(e.target.value); setSelected({}); setIngestResults([]); setErr(null); }}
              className="mt-1 w-full rounded-xl border border-stroke bg-inset px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
            >
              {agents.map((a) => (
                <option key={a.id} value={String(a.id)}>
                  {a.name} (#{a.id})
                </option>
              ))}
              {agents.length === 0 ? <option value="">No agents yet</option> : null}
            </select>
          </label>

          {agents.length === 0 ? (
            <div className="rounded-xl border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-sm text-warning">
              No agent exists yet — topics belong to an agent.{" "}
              <a href="/agents/new" className="underline">Create an agent</a> first.
            </div>
          ) : null}
          {/* One job at a time: seed, RSS, or sources — previously all three
              boxes stacked into one long column. */}
          <SectionTabs
            keepMounted
            defaultTab="seed"
            tabs={[
              {
                id: "seed",
                label: "Starter topics",
                content: (
          <div className="rounded-xl border border-stroke bg-inset p-3">
            <div className="text-xs text-muted">Starter topics (one per line)</div>
            <textarea
              aria-label="Starter topics (one per line)"
              placeholder={"One topic per line, e.g.\nRisk management basics\nPosition sizing 101"}
              value={seedText}
              onChange={(e) => setSeedText(e.target.value)}
              rows={6}
              className="mt-2 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
            />
            <button
              type="button"
              onClick={seedTopics}
              disabled={loading || !agentId || !seedText.trim()}
              title={!agentId ? "Create an agent first" : !seedText.trim() ? "Type at least one topic" : undefined}
              className="mt-3 w-full rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium text-foreground/85 hover:bg-surface-2 disabled:opacity-60"
            >
              Seed Topics
            </button>
          </div>
                ),
              },
              {
                id: "rss",
                label: "RSS feeds",
                content: (
          <div className="rounded-xl border border-stroke bg-inset p-3">
            <div className="text-xs text-muted">RSS feed URLs — paste as many as you like, one per line</div>
            <textarea
              aria-label="RSS feed URLs (one per line)"
              placeholder={"https://example.com/feed.xml\nhttps://news.example.org/rss\nanother-site.com/atom.xml"}
              value={rssUrl}
              onChange={(e) => setRssUrl(e.target.value)}
              rows={6}
              spellCheck={false}
              className="mt-2 w-full resize-y rounded-xl border border-stroke bg-inset-2 px-3 py-2 font-mono text-xs text-foreground outline-none focus:border-stroke-2"
            />
            <p className="mt-1 text-xs text-muted">
              {rssLines.length ? `${rssLines.length} feed${rssLines.length === 1 ? "" : "s"} ready. ` : ""}
              Duplicates are skipped automatically. A site URL without a feed path is
              found automatically when topics are fetched.
            </p>
            <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
              <button
                type="button"
                onClick={addRss}
                disabled={loading || !agentId || !rssLines.length}
                className="min-h-11 rounded-xl border border-stroke bg-surface px-4 py-2 text-sm font-medium text-foreground/85 hover:bg-surface-2 disabled:opacity-60"
              >
                {loading ? "Adding…" : `Add ${rssLines.length || ""} RSS source${rssLines.length === 1 ? "" : "s"}`.trim()}
              </button>
              <button
                type="button"
                onClick={ingestRss}
                disabled={loading || !agentId}
                className="min-h-11 rounded-xl border border-emerald-300/20 bg-emerald-300/10 px-4 py-2 text-sm font-medium text-success hover:bg-emerald-300/15 disabled:opacity-60"
              >
                Fetch topics now
              </button>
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
                ),
              },
              {
                id: "sources",
                label: "Sources",
                count: String(sources.length),
                content: (
          <div className="rounded-xl border border-stroke bg-inset p-3">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs text-muted">Sources ({sources.length})</div>
              <button
                type="button"
                onClick={() => void refresh()}
                disabled={loading || !agentId}
                className="min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
              >
                Refresh
              </button>
            </div>
            {sources.length ? (
              <div className="mt-2 space-y-2">
                {sources.map((s) => {
                  const url = String((s.config || {})["url"] || "");
                  return (
                    <div
                      key={s.id}
                      className="rounded-lg border border-stroke bg-inset-2 px-2 py-2 text-xs text-foreground/75"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-xs text-muted-2">
                            #{s.id} · {s.kind} {s.enabled ? "" : "(disabled)"}
                          </div>
                          {url ? (
                            <div className="mt-1 truncate font-mono text-xs text-muted-2">
                              {url}
                            </div>
                          ) : (
                            <div className="mt-1 text-xs text-muted">No URL</div>
                          )}
                          {s.last_error ? <div className="mt-1 text-xs text-danger">{s.last_error}{s.consecutive_failures ? ` (${s.consecutive_failures} failed attempt${s.consecutive_failures === 1 ? "" : "s"})` : ""}</div> : null}
                          {!s.enabled && s.consecutive_failures ? <div className="mt-1 text-xs text-warning">Auto-disabled after repeated failures. Re-enable to retry.</div> : null}
                          {s.enabled && s.next_retry_at ? <div className="mt-1 text-xs text-muted-2">Next automatic retry: {new Date(s.next_retry_at).toLocaleString()}</div> : null}
                          {s.last_success_at ? <div className="mt-1 text-xs text-muted-2">Last fetched: {new Date(s.last_success_at).toLocaleString()}</div> : null}
                        </div>
                        <button type="button" onClick={() => void toggleSource(s)} disabled={loading || !agentId} className="min-h-11 shrink-0 rounded-lg border border-stroke bg-surface px-3 py-2 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60">{s.enabled ? "Disable" : "Enable"}</button>
                        <button
                          type="button"
                          onClick={() => deleteSource(s.id)}
                          disabled={loading || !agentId}
                          className="shrink-0 rounded-lg border border-rose-300/20 bg-rose-300/10 px-2 py-1 text-xs text-danger hover:bg-rose-300/15 disabled:opacity-60"
                        >
                          Delete
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="mt-2 text-xs text-muted">No sources yet. Add an RSS feed above.</div>
            )}
          </div>
                ),
              },
            ]}
          />

          {err ? <div className="text-xs text-danger">{err}</div> : null}
          <div className="text-xs text-muted">
            Selected: {selectedAgent ? selectedAgent.name : "-"} | Sources: {sources.length} | New topics: {newCount}
          </div>

          {/* Refresh button moved into Sources card above */}
        </div>
      </div>

      <div className="rounded-2xl border border-stroke bg-surface">
        <div className="flex items-center justify-between gap-4 border-b border-stroke px-5 py-4 text-sm text-foreground/70">
          <div className="flex items-center gap-3">
            <span>Topics ({topics.length})</span>
            <span className="text-xs text-muted">new: {newCount}</span>
            {selectedCount ? <span className="text-xs text-muted">selected: {selectedCount}</span> : null}
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={selectAllVisible}
              disabled={loading || !agentId || visibleTopics.length === 0}
              className="min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
            >
              Select all
            </button>
            <button
              type="button"
              onClick={clearSelection}
              disabled={loading || selectedCount === 0}
              className="min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={deleteSelected}
              disabled={loading || !agentId || selectedCount === 0}
              className="min-w-11 rounded-lg border border-rose-300/20 bg-rose-300/10 px-3 py-1 text-xs text-danger hover:bg-rose-300/15 disabled:opacity-60"
            >
              Delete selected
            </button>
          </div>
        </div>
        <div>
          <table className="w-full table-fixed text-left text-sm">
            <thead className="text-xs text-muted-2">
              <tr>
                <th className="w-12 px-3 py-3 font-medium"><span className="sr-only">Select</span></th>
                <th className="px-3 py-3 font-medium">Title</th>
                <th className="w-24 px-3 py-3 font-medium">Status</th>
                <th className="hidden w-40 px-3 py-3 font-medium xl:table-cell">Published</th>
                <th className="w-24 px-3 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stroke">
              {visibleTopics.map((t) => (
                <tr key={t.id} className="text-foreground/80">
                  <td data-label="Selected" className="px-3 py-4">
                    <input
                      type="checkbox"
                      aria-label={`Select topic: ${t.title}`}
                      checked={Boolean(selected[t.id])}
                      onChange={() => toggleOne(t.id)}
                    />
                  </td>
                  <td data-label="Title" className="px-3 py-4">
                    <div className="break-words text-sm text-foreground/85">{t.title}</div>
                    {t.url ? (
                      <div className="mt-1 truncate font-mono text-xs text-muted">
                        {t.url}
                      </div>
                    ) : null}
                  </td>
                  <td data-label="Status" className="px-3 py-4 text-xs text-muted">{t.status}</td>
                  <td data-label="Published" className="hidden px-3 py-4 text-xs text-muted xl:table-cell">
                    {t.published_at ? new Date(t.published_at).toLocaleString() : "-"}
                  </td>
                  <td data-label="Actions" className="px-3 py-4">
                    <button
                      type="button"
                      onClick={() => deleteOne(t.id)}
                      disabled={loading || !agentId}
                      className="min-w-11 rounded-lg border border-rose-300/20 bg-rose-300/10 px-3 py-1 text-xs text-danger hover:bg-rose-300/15 disabled:opacity-60"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
              {topics.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-sm text-muted">
                    No topics yet. Add starter topics or an RSS feed above, then fetch topics.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
