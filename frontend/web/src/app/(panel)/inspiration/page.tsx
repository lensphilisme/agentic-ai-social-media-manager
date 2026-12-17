"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { TopBar } from "@/components/TopBar";
import { apiGetJson, apiPostJson } from "@/lib/api";

type Entry = {
  id: string; platform: string; category: string; format: string;
  creator: string; title: string; url: string | null; hook: string | null;
  caption_style: string | null; edit_tags: string[]; why_it_worked: string;
  view_count: number | null; like_count: number | null;
  outcome: string | null; credit: string;
};
type Facet = { value: string; count: number };
type BankResponse = {
  total: number; bank_total: number; limit: number; offset: number;
  items: Entry[];
  facets: { platform: Facet[]; category: Facet[]; format: Facet[] };
};
type AgentRow = { id: number; name: string };

const PAGE_SIZE = 24;

function compactCount(value: number | null): string | null {
  if (value === null || value === undefined) return null;
  return new Intl.NumberFormat(undefined, { notation: "compact" }).format(value);
}

/**
 * Inspiration: browse/search the existing viral/competitor bank and turn
 * an entry into a draft topic for an agent. The topic brief preserves the
 * creator credit and source link and never copies the original title,
 * hook, or wording — it teaches the pattern, in the agent's own voice.
 */
export default function InspirationPage() {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [platform, setPlatform] = useState("");
  const [category, setCategory] = useState("");
  const [format, setFormat] = useState("");
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<BankResponse | null>(null);
  const [agents, setAgents] = useState<AgentRow[]>([]);
  const [agentId, setAgentId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [inspiringId, setInspiringId] = useState("");

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const params = new URLSearchParams({
        q: search, platform, category, format,
        limit: String(PAGE_SIZE), offset: String(offset),
      });
      const bank = await apiGetJson<BankResponse>(`/workspace/viral-bank?${params}`, { signal });
      if (!signal?.aborted) {
        setData(bank);
        setError("");
      }
    } catch (e) {
      if (!signal?.aborted) {
        setError(e instanceof Error ? e.message : "Could not load the viral bank.");
      }
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [search, platform, category, format, offset]);

  useEffect(() => {
    const request = new AbortController();
    const timer = window.setTimeout(() => void load(request.signal), 0);
    return () => { window.clearTimeout(timer); request.abort(); };
  }, [load]);

  useEffect(() => {
    let cancelled = false;
    apiGetJson<AgentRow[]>("/agents?user_id=1")
      .then((rows) => {
        if (cancelled) return;
        setAgents(rows || []);
        setAgentId((prev) => prev || (rows?.[0] ? String(rows[0].id) : ""));
      })
      .catch(() => { if (!cancelled) setAgents([]); });
    return () => { cancelled = true; };
  }, []);

  async function saveToIdeas(entry: Entry) {
    setInspiringId(entry.id);
    setError("");
    setNotice("");
    try {
      await apiPostJson("/ideas", {
        title: entry.title || "Viral bank idea",
        body: [entry.why_it_worked, entry.hook ? `Hook pattern: ${entry.hook}` : "",
               entry.credit].filter(Boolean).join("\n\n"),
        source_type: "viral",
        source_url: entry.url,
        tags: [entry.category, entry.format].filter(Boolean),
        niche: entry.category || "",
        agent_id: agentId ? Number(agentId) : null,
      });
      setNotice("Saved to your Ideas board — convert it there when you are ready.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save that idea.");
    } finally {
      setInspiringId("");
    }
  }

  async function inspireWith(entry: Entry) {
    if (!agentId) {
      setError("Create an agent first, then use a bank entry as inspiration for it.");
      return;
    }
    setInspiringId(entry.id);
    setError("");
    setNotice("");
    try {
      const result = await apiPostJson<{ created: boolean; credit: string; note: string }>(
        "/workspace/viral-bank/inspire",
        { entry_id: entry.id, agent_id: Number(agentId) },
      );
      setNotice(
        result.created
          ? `Draft topic created for ${agents.find((a) => String(a.id) === agentId)?.name || "your agent"}. ${result.credit}. ${result.note}`
          : `That inspiration topic already exists for this agent. ${result.credit}.`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not create the inspiration topic.");
    } finally {
      setInspiringId("");
    }
  }

  const filterSelect = (
    label: string, value: string, setValue: (v: string) => void, facets: Facet[] | undefined,
  ) => (
    <label className="min-w-0 flex-1 text-xs text-muted">
      {label}
      <select
        className="field mt-1 min-h-11"
        value={value}
        onChange={(e) => { setValue(e.target.value); setOffset(0); }}
      >
        <option value="">All</option>
        {(facets || []).map((f) => (
          <option key={f.value} value={f.value}>{f.value} ({f.count})</option>
        ))}
      </select>
    </label>
  );

  return (
    <div className="space-y-5">
      <TopBar title="Inspiration" />
      <p className="max-w-3xl text-sm text-muted">
        Browse the viral bank{data ? ` (${data.bank_total.toLocaleString()} catalogued posts)` : ""} by
        platform, category, or format. “Use as inspiration” creates a draft
        topic for your agent that keeps the creator credit and teaches the
        pattern — never a verbatim copy of the original.
      </p>

      <section className="panel space-y-3" aria-label="Search the viral bank">
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => { e.preventDefault(); setSearch(query.trim()); setOffset(0); }}
        >
          <label className="min-w-0 flex-1 text-xs text-muted">
            Search creator, title, category, or pattern
            <input
              className="field mt-1 min-h-11"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g. money, carousel, Zach King…"
            />
          </label>
          <button type="submit" className="action action-primary min-h-11 self-end">Search</button>
        </form>
        <div className="flex flex-col gap-2 sm:flex-row">
          {filterSelect("Platform", platform, setPlatform, data?.facets.platform)}
          {filterSelect("Category", category, setCategory, data?.facets.category)}
          {filterSelect("Format", format, setFormat, data?.facets.format)}
          <label className="min-w-0 flex-1 text-xs text-muted">
            Agent for new topics
            <select className="field mt-1 min-h-11" value={agentId} onChange={(e) => setAgentId(e.target.value)}>
              {agents.length === 0 ? <option value="">No agents yet</option> : null}
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
        </div>
        {agents.length === 0 ? (
          <p className="text-xs text-warning">
            No agents yet — <Link href="/agents/new" className="underline">create an agent</Link> to
            turn inspiration into draft topics.
          </p>
        ) : null}
      </section>

      {error ? <p role="alert" className="panel text-sm text-danger">{error}</p> : null}
      {notice ? (
        <p role="status" className="panel text-sm text-success">
          {notice} <Link href="/topics" className="underline">Open Topics</Link> · <Link href="/ideas" className="underline">Open Ideas</Link>
        </p>
      ) : null}
      <p className="text-xs text-muted" role="status">
        {loading ? "Loading the bank…" : data ? `${data.total.toLocaleString()} matching entries` : ""}
      </p>

      {data && !loading && data.items.length === 0 ? (
        <div className="panel text-sm text-muted">
          Nothing matches that search. Try fewer words or clear a filter.
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {(data?.items || []).map((entry) => {
          const views = compactCount(entry.view_count);
          const likes = compactCount(entry.like_count);
          return (
            <article key={entry.id} className="panel flex min-w-0 flex-col gap-2">
              <div className="flex flex-wrap gap-1.5 text-[11px]">
                <span className="status-pill">{entry.platform}</span>
                <span className="status-pill">{entry.category}</span>
                <span className="status-pill">{entry.format}</span>
                {entry.outcome ? <span className="status-pill">{entry.outcome}</span> : null}
              </div>
              <h2 className="break-words font-semibold leading-snug">{entry.title || "Untitled entry"}</h2>
              <p className="text-sm text-muted">by {entry.creator}</p>
              {entry.why_it_worked ? (
                <p className="text-sm text-foreground/80">{entry.why_it_worked}</p>
              ) : null}
              {entry.hook ? (
                <p className="break-words text-xs text-muted">Hook: “{entry.hook}”</p>
              ) : null}
              {entry.edit_tags.length ? (
                <p className="text-xs text-muted">Pattern: {entry.edit_tags.join(" · ")}</p>
              ) : null}
              {views || likes ? (
                <p className="text-xs text-muted">
                  {views ? `${views} views` : ""}{views && likes ? " · " : ""}{likes ? `${likes} likes` : ""}
                  {" "}(dated snapshot from the bank)
                </p>
              ) : null}
              <div className="mt-auto flex flex-wrap gap-2 pt-2">
                <button
                  type="button"
                  className="action action-primary min-h-11"
                  disabled={!agentId || inspiringId === entry.id}
                  onClick={() => void inspireWith(entry)}
                >
                  {inspiringId === entry.id ? "Creating topic…" : "Use as inspiration"}
                </button>
                <button
                  type="button"
                  className="action min-h-11"
                  disabled={inspiringId === entry.id}
                  onClick={() => void saveToIdeas(entry)}
                >
                  Save to Ideas
                </button>
                {entry.url ? (
                  <a
                    href={entry.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="action min-h-11"
                  >
                    View original
                  </a>
                ) : null}
              </div>
              <p className="break-all text-[11px] text-muted-2">{entry.credit}</p>
            </article>
          );
        })}
      </div>

      <div className="flex items-center justify-between gap-3">
        <button
          type="button" className="action min-h-11" disabled={offset === 0 || loading}
          onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
        >
          Previous
        </button>
        <span className="text-xs text-muted">
          Page {Math.floor(offset / PAGE_SIZE) + 1}
          {data ? ` of ${Math.max(1, Math.ceil(data.total / PAGE_SIZE))}` : ""}
        </span>
        <button
          type="button" className="action min-h-11"
          disabled={loading || !data || offset + PAGE_SIZE >= data.total}
          onClick={() => setOffset(offset + PAGE_SIZE)}
        >
          Next
        </button>
      </div>
    </div>
  );
}
