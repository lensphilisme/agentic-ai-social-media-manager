"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";

import { apiDeleteJson, apiGetJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { SectionTabs } from "@/components/SectionTabs";
import { scrollIntoViewSafe } from "@/lib/motion";
import { readUrlParam, useUrlState, useUrlValueState, writeUrlParams } from "@/lib/url-state";
import {
  DraftBanner, Pager, SearchableSelect, SortHeader,
  filterInputKeys, useAutosaveDraft, useColumnPrefs,
} from "@/components/FormKit";
import { ToastStack, useToasts } from "@/components/FormKitToast";
import {
  filterRows, invalidLines, paginate, parsePasteList, readPref, sortRows,
  urlLike, writePref, type SortDir,
} from "@/lib/form-utils";
import {
  FEED_STATE_LABELS, feedHealthSummary, feedState, looksLikeOpml,
  parseOpmlUrls, type FeedState,
} from "@/lib/topic-ux";
import {
  bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str,
} from "@/lib/api-shape";
import dynamic from "next/dynamic";
import { ListSkeleton } from "@/components/Skeleton";
import type { TrendCluster } from "./TopicsTrends";
import type { SourceHealth, TopicSource } from "./TopicsSources";
import type { RssBulkResult, RssIngestResult } from "./TopicsRssTab";

// Wave 71: trends panel lazy-loads (below the sources column on
// mobile, secondary to the topic list) instead of riding in the
// /topics sync chunk. Wave 96: ssr:false (Wave 80 precedent) —
// both panels render from client-fetched data, SSR only painted
// the skeleton, and dynamic-with-SSR still counted sync bytes.
const TopicsSources = dynamic(
  () => import("./TopicsSources").then((m) => m.TopicsSources),
  { ssr: false, loading: () => <ListSkeleton label="Loading sources…" rows={2} /> },
);
// Wave 113: RSS tab loads on first visit (SectionTabs leaves
// unvisited tabs unrendered) instead of riding in /topics sync JS.
const TopicsRssTab = dynamic(
  () => import("./TopicsRssTab").then((m) => m.TopicsRssTab),
  { ssr: false, loading: () => <ListSkeleton label="Loading RSS feeds…" rows={2} /> },
);
const TopicsTrends = dynamic(
  () => import("./TopicsTrends").then((m) => m.TopicsTrends),
  { ssr: false, loading: () => <ListSkeleton label="Loading trends…" rows={2} /> },
);

type AgentRow = { id: number; name: string; page_id: number };
type Topic = { id: number; agent_id: number; title: string; url?: string | null; status: string; published_at?: string | null; created_at: string };

/**
 * Wave 70: topics payloads sanitised at the fetch boundary
 * (api-shape contract). Whole payload wrong shape = honest error;
 * bad agent/source/topic/health/trend rows drop + count. Action
 * counts must be real numbers — a malformed answer is reported as
 * unconfirmed, never as invented inserted/saved totals.
 */
const optDate = (v: unknown): string | null =>
  typeof v === "string" && v ? v.slice(0, 100) : null;
const strList = (v: unknown, maxItems: number, maxLen: number): string[] =>
  Array.isArray(v)
    ? v.filter((x): x is string => typeof x === "string" && Boolean(x.trim()))
        .slice(0, maxItems).map((x) => x.slice(0, maxLen))
    : [];

function cleanAgentRows(raw: unknown) {
  return cleanRows<AgentRow>(raw, (row) => {
    const id = idNum(row.id);
    const name = str(row.name, "", 200);
    if (id === null || !name) return null;
    return { id, name, page_id: idNum(row.page_id) ?? 0 };
  }, (a) => a.id);
}

function cleanSources(raw: unknown) {
  if (!Array.isArray(raw)) {
    throw new Error("Topic sources could not be loaded — try again in a moment.");
  }
  return cleanRows<TopicSource>(raw, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    const config = isRec(row.config) ? row.config : {};
    return {
      id, agent_id: idNum(row.agent_id) ?? 0,
      kind: str(row.kind, "rss", 50),
      config: { ...config, url: str(config.url, "", 2048) },
      enabled: bool(row.enabled),
      created_at: str(row.created_at, "", 100),
      last_success_at: optDate(row.last_success_at),
      last_error: typeof row.last_error === "string" && row.last_error
        ? row.last_error.slice(0, 1000) : null,
      consecutive_failures: Math.max(0, Math.floor(num(row.consecutive_failures))),
      next_retry_at: optDate(row.next_retry_at),
    };
  }, (s) => s.id);
}

function cleanTopics(raw: unknown) {
  if (!Array.isArray(raw)) {
    throw new Error("Topics could not be loaded — try again in a moment.");
  }
  return cleanRows<Topic>(raw, (row) => {
    const id = idNum(row.id);
    const title = str(row.title, "", 500);
    if (id === null || !title) return null;
    return {
      id, agent_id: idNum(row.agent_id) ?? 0, title,
      url: typeof row.url === "string" && row.url ? row.url.slice(0, 2048) : null,
      status: str(row.status, "new", 50),
      published_at: optDate(row.published_at),
      created_at: str(row.created_at, "", 100),
    };
  }, (t) => t.id);
}

function cleanHealth(raw: unknown): { health: Record<number, SourceHealth>; dropped: number } {
  if (!isRec(raw) || !Array.isArray(raw.sources)) return { health: {}, dropped: 1 };
  const cleaned = cleanRows<SourceHealth>(raw.sources, (row) => {
    const sourceId = idNum(row.source_id);
    if (sourceId === null) return null;
    const state = str(row.state, "", 50);
    return {
      source_id: sourceId,
      state: (Object.keys(FEED_STATE_LABELS).includes(state)
        ? state : "never_fetched") as FeedState,
      topic_count: Math.max(0, Math.floor(num(row.topic_count))),
      new_topic_count: Math.max(0, Math.floor(num(row.new_topic_count))),
    };
  }, (h) => h.source_id);
  return {
    health: Object.fromEntries(cleaned.rows.map((row) => [row.source_id, row])),
    dropped: cleaned.dropped,
  };
}

function cleanTrends(raw: unknown) {
  if (!isRec(raw) || !Array.isArray(raw.clusters)) {
    throw new Error("Trends could not be loaded — try again in a moment.");
  }
  return cleanRows<TrendCluster>(raw.clusters, (row) => {
    const keywords = strList(row.keywords, 12, 100);
    const sampleTitles = strList(row.sample_titles, 5, 500);
    if (!keywords.length && !sampleTitles.length) return null;
    return {
      keywords, sample_titles: sampleTitles,
      topic_count: Math.max(0, Math.floor(num(row.topic_count))),
      source_count: Math.max(0, Math.floor(num(row.source_count))),
      trend_score: num(row.trend_score),
      newest_at: optDate(row.newest_at),
    };
  }, (_c, i) => i);
}

function cleanRssResults(raw: unknown): { rows: RssBulkResult[]; dropped: number } {
  if (!isRec(raw) || !Array.isArray(raw.results)) {
    throw new Error("That may have been saved, but the result could not be read. Refresh to check before adding it again.");
  }
  return cleanRows<RssBulkResult>(raw.results, (row) => {
    const inputUrl = str(row.input_url, "", 2048);
    if (!inputUrl) return null;
    const status = row.status === "created" || row.status === "duplicate"
      ? row.status : "error";
    return {
      input_url: inputUrl, status,
      url: typeof row.url === "string" && row.url ? row.url.slice(0, 2048) : null,
      source_id: idNum(row.source_id),
      error: typeof row.error === "string" && row.error
        ? row.error.slice(0, 1000) : null,
    };
  }, (_r, i) => i);
}

/** A required count from an action answer, or null when malformed. */
const countOf = (raw: unknown, key: string): number | null => {
  if (!isRec(raw)) return null;
  const n = numOrNull(raw[key]);
  return n !== null && n >= 0 ? Math.floor(n) : null;
};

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

  // Wave 64: tab + agent + status/search/sort are deep-linkable
  // (?tab=rss&agent_id=2&status=new&q=…&sort=title-asc); Back/Forward
  // restore the exact view, invalid values fall back + scrub.
  const [query, setQuery, setQueryLocal] = useUrlValueState(
    "q", (raw) => (raw.trim() ? raw.slice(0, 120) : null), "",
    { omitWhen: "", debounceMs: 400 });
  const [statusFilter, setStatusFilter, setStatusLocal] = useUrlState(
    "status", ["", "new", "claimed", "used", "skipped"] as const, "",
    { omitWhen: "" });
  const [sort, setSort] = useUrlState(
    "sort",
    ["published-desc", "published-asc", "title-asc", "title-desc",
     "status-asc", "status-desc"] as const,
    "published-desc", { omitWhen: "published-desc" });
  const sortKey = sort.split("-")[0] as "title" | "status" | "published";
  const sortDir = sort.split("-")[1] as SortDir;
  const [page, setPage] = useState(1);
  const [pageSize, setPageSizeState] = useState(() =>
    typeof window === "undefined" ? 25 : readPref("topics-page-size", 25));
  const columns = useColumnPrefs("topics-columns", [
    { id: "status", label: "Status" }, { id: "published", label: "Published" },
  ]);
  const { toasts, undoable, dismiss, pause: pauseToast, resume: resumeToast } = useToasts();
  const seedDraft = useAutosaveDraft("topics-seed-draft", seedText);
  const rssDraft = useAutosaveDraft("topics-rss-draft", rssUrl);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [health, setHealth] = useState<Record<number, SourceHealth>>({});
  const [sourceFilter, setSourceFilter] = useState<FeedState | "">("");
  const [sourceQuery, setSourceQuery] = useState("");
  const [selectedSources, setSelectedSources] = useState<Record<number, boolean>>({});
  const [trends, setTrends] = useState<TrendCluster[]>([]);
  const [trendWindow, setTrendWindow] = useState(7);
  const [trendsLoading, setTrendsLoading] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [dropped, setDropped] = useState(0);
  const agentsDroppedRef = useRef(0);
  const [trendErr, setTrendErr] = useState("");

  const selectedAgent = useMemo(() => {
    const id = Number(agentId);
    return agents.find((a) => a.id === id) || null;
  }, [agents, agentId]);

  const agentsRef = useRef<AgentRow[]>([]);
  const agentIdRef = useRef("");
  useEffect(() => { agentsRef.current = agents; }, [agents]);
  useEffect(() => { agentIdRef.current = agentId; }, [agentId]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const raw: unknown = await apiGetJson(`/agents?user_id=${userId}&summary=true`);
        if (cancelled) return;
        if (!Array.isArray(raw)) {
          throw new Error("Agents could not be loaded — try again in a moment.");
        }
        const cleaned = cleanAgentRows(raw);
        const list = cleaned.rows;
        agentsDroppedRef.current = cleaned.dropped;
        if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
        setAgents(list);
        // ?agent_id= wins when it names a real agent; a stale/foreign
        // id falls back to the first agent and is corrected in the
        // URL (replace — no extra Back step). No param: adopt the
        // first agent into the URL the same way, so a copied link
        // always names the agent on screen.
        const wanted = readUrlParam("agent_id");
        const chosen = list.find((a) => String(a.id) === wanted) ?? list[0];
        if (chosen) {
          setAgentId(String(chosen.id));
          if (wanted !== String(chosen.id)) {
            writeUrlParams({ agent_id: String(chosen.id) }, "replace");
          }
        } else if (wanted !== null) {
          writeUrlParams({ agent_id: null }, "replace");
        }
      } catch (e) {
        if (cancelled) return;
        setAgents([]);
        setAgentId("");
        // Honest failure, not a misleading "No agent exists yet".
        setErr(e instanceof Error ? e.message : "Agents could not be loaded — try again in a moment.");
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [userId]);

  // Back/Forward across agent switches. Only react when the agent
  // actually changes — a tab/filter popstate must not clear the
  // topic selection.
  useEffect(() => {
    const onPopState = () => {
      const raw = readUrlParam("agent_id");
      const list = agentsRef.current;
      const valid = raw !== null && /^\d+$/.test(raw)
        && (!list.length || list.some((a) => String(a.id) === raw));
      const next = valid ? (raw as string)
        : list[0] ? String(list[0].id) : "";
      if (!valid && raw !== null) {
        writeUrlParams({ agent_id: next || null }, "replace");
      }
      if (next !== agentIdRef.current) {
        setAgentId(next);
        setSelected({});
        setIngestResults([]);
        setErr(null);
        setPage(1);
      }
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const refresh = useCallback(async (signal?: AbortSignal) => {
    if (!agentId) return;
    setLoading(true);
    setErr(null);
    try {
      const [s, t, h] = await Promise.all([
        apiGetJson<unknown>(`/topics/sources?agent_id=${agentId}`, { signal }),
        apiGetJson<unknown>(`/topics?agent_id=${agentId}&limit=120`, { signal }),
        apiGetJson<unknown>(`/topics/sources/health?agent_id=${agentId}`, { signal })
          .catch(() => null),
      ]);
      if (signal?.aborted) return;
      const sourcesClean = cleanSources(s);
      const topicsClean = cleanTopics(t);
      const healthClean = cleanHealth(h);
      setSources(sourcesClean.rows);
      setTopics(topicsClean.rows);
      setHealth(healthClean.health);
      setDropped(agentsDroppedRef.current + sourcesClean.dropped
        + topicsClean.dropped + healthClean.dropped);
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

  const filteredTopics = useMemo(() => {
    const byStatus = statusFilter ? topics.filter((t) => t.status === statusFilter) : topics;
    const searched = filterRows(byStatus, query, (t) => `${t.title} ${t.url ?? ""} ${t.status}`);
    return sortRows(searched, (t) =>
      sortKey === "title" ? t.title : sortKey === "status" ? t.status : t.published_at ?? t.created_at,
    sortDir);
  }, [topics, statusFilter, query, sortKey, sortDir]);
  const pageData = paginate(filteredTopics, page, pageSize);
  const visibleTopics = pageData.rows;
  const statuses = useMemo(() => [...new Set(topics.map((t) => t.status))].sort(), [topics]);
  function toggleSort(key: typeof sortKey) {
    const dir = key === sortKey
      ? (sortDir === "asc" ? "desc" : "asc")
      : (key === "title" ? "asc" : "desc");
    setSort(`${key}-${dir}` as typeof sort);
    setPage(1);
  }
  function setPageSize(size: number) {
    setPageSizeState(size); writePref("topics-page-size", size); setPage(1);
  }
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

  function deleteOne(id: number) {
    if (!agentId) return;
    const removed = topics.find((t) => t.id === id);
    if (!removed) return;
    setTopics((list) => list.filter((t) => t.id !== id));
    undoable(`Deleted topic “${removed.title.slice(0, 60)}”.`,
      () => { void apiDeleteJson(`/topics/${id}?agent_id=${agentId}`)
        .catch(() => { setErr("That topic could not be deleted on the server."); void refresh(); }); },
      () => setTopics((list) => [removed, ...list]));
  }

  function deleteSelected() {
    if (!agentId) return;
    const ids = Object.entries(selected).filter(([, v]) => v).map(([k]) => Number(k)).filter((n) => n > 0);
    if (!ids.length) return;
    const removed = topics.filter((t) => ids.includes(t.id));
    const savedSelection = selected;
    setTopics((list) => list.filter((t) => !ids.includes(t.id)));
    clearSelection();
    undoable(`Deleted ${removed.length} topic${removed.length === 1 ? "" : "s"}.`,
      () => { void apiPostJson("/topics/bulk-delete", { agent_id: Number(agentId), topic_ids: ids })
        .catch(() => { setErr("Those topics could not be deleted on the server."); void refresh(); }); },
      () => { setTopics((list) => [...removed, ...list]); setSelected(savedSelection); });
  }

  const rssLines = parsePasteList(rssUrl);
  const rssInvalid = invalidLines(rssUrl, urlLike);
  const rssValid = rssLines.filter((line) => !urlLike(line));

  async function addRss() {
    if (!agentId) return;
    if (looksLikeOpml(rssUrl)) { await importOpmlText(rssUrl); setRssUrl(""); return; }
    if (!rssValid.length) return;
    setLoading(true);
    setErr(null);
    setRssResults([]);
    try {
      // Chunked to the API's per-request cap; every line gets its own
      // created / duplicate / error result — one bad line blocks nothing.
      const all: RssBulkResult[] = [];
      for (let i = 0; i < rssValid.length; i += 100) {
        const raw: unknown = await apiPostJson("/topics/sources/bulk", {
          agent_id: Number(agentId),
          urls: rssValid.slice(i, i + 100),
          enabled: true,
        });
        const cleaned = cleanRssResults(raw);
        if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
        all.push(...cleaned.rows);
      }
      setRssResults(all);
      // Keep only the lines that still need fixing; added/duplicate
      // lines are done and clear out of the box.
      const failed = all.filter((r) => r.status === "error").map((r) => r.input_url);
      setRssUrl(failed.join("\n"));
      if (!failed.length) rssDraft.clearDraft();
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

  function deleteSource(sourceId: number) {
    if (!agentId) return;
    const removed = sources.find((src) => src.id === sourceId);
    if (!removed) return;
    setSources((list) => list.filter((src) => src.id !== sourceId));
    undoable("Deleted source. Topics already collected from it remain.",
      () => { void apiDeleteJson(`/topics/sources/${sourceId}?agent_id=${agentId}`)
        .catch(() => { setErr("That source could not be deleted on the server."); void refresh(); }); },
      () => setSources((list) => [removed, ...list]));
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
      const items = parsePasteList(seedText, { keepHash: true });
      const raw: unknown = await apiPostJson(
        "/topics/seed", { agent_id: Number(agentId), topics: items });
      const inserted = countOf(raw, "inserted");
      if (inserted === null) {
        throw new Error("Those topics may have been saved, but the result could not be read. Refresh to check before adding them again.");
      }
      const skipped = countOf(raw, "skipped_duplicates") ?? 0;
      setNotice(`Added ${inserted} topic(s)${skipped ? `, ${skipped} already existed` : ""}.`);
      setSeedText("");
      seedDraft.clearDraft();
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
      const raw: unknown = await apiPostJson(
        `/topics/ingest/rss?agent_id=${agentId}`, {});
      if (!isRec(raw) || !Array.isArray(raw.results)) {
        throw new Error("Feeds may have been read, but the result could not be shown. Refresh to see the topics.");
      }
      const cleaned = cleanRows<RssIngestResult>(raw.results, (row) => {
        const sourceId = idNum(row.source_id);
        if (sourceId === null) return null;
        return {
          source_id: sourceId, url: str(row.url, "", 2048),
          ok: bool(row.ok),
          inserted: Math.max(0, Math.floor(num(row.inserted))),
          error: typeof row.error === "string" && row.error
            ? row.error.slice(0, 1000) : null,
        };
      }, (r) => r.source_id);
      if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
      setIngestResults(cleaned.rows);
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

  const loadTrends = useCallback(async () => {
    if (!agentId) return;
    setTrendsLoading(true);
    try {
      const raw: unknown = await apiGetJson(
        `/topics/trends?agent_id=${agentId}&window_days=${trendWindow}&limit=12`);
      const cleaned = cleanTrends(raw);
      if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
      setTrends(cleaned.rows);
      setTrendErr("");
    } catch (e) {
      setTrends([]);
      setTrendErr(e instanceof Error ? e.message : "Trends could not be loaded — try again in a moment.");
    } finally {
      setTrendsLoading(false);
    }
  }, [agentId, trendWindow]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadTrends(), 0);
    return () => window.clearTimeout(timer);
  }, [loadTrends]);

  async function sourceBulkAction(action: "enable" | "disable" | "delete" | "retry", ids?: number[]) {
    const target = ids ?? Object.entries(selectedSources)
      .filter(([, v]) => v).map(([k]) => Number(k));
    if (!agentId || !target.length) return;
    setBusyAction(`sources-${action}`); setErr(null); setNotice("");
    try {
      const raw: unknown = await apiPostJson(
        "/topics/sources/bulk-action",
        { agent_id: Number(agentId), source_ids: target, action });
      const succeeded = countOf(raw, "succeeded");
      const failed = countOf(raw, "failed");
      if (succeeded === null || failed === null || !isRec(raw) || !Array.isArray(raw.results)) {
        throw new Error("That action may have run, but its result could not be read. Refresh to check before trying again.");
      }
      const results = cleanRows(raw.results, (row) => {
        const sourceId = idNum(row.source_id);
        if (sourceId === null) return null;
        return {
          source_id: sourceId, ok: bool(row.ok),
          inserted: Math.max(0, Math.floor(num(row.inserted))),
          error: typeof row.error === "string" && row.error
            ? row.error.slice(0, 1000) : undefined,
        };
      }, (r) => r.source_id);
      const inserted = results.rows.reduce((sum, r) => sum + r.inserted, 0);
      const firstError = results.rows.find((r) => !r.ok)?.error;
      setNotice(
        action === "retry"
          ? `Retried ${succeeded} feed(s), +${inserted} topics.${failed ? ` ${failed} still failing${firstError ? `: ${firstError}` : ""}.` : ""}`
          : `${action === "delete" ? "Deleted" : action === "enable" ? "Enabled" : "Disabled"} ${succeeded} source(s).${failed ? ` ${failed} failed.` : ""}`);
      setSelectedSources({});
      await refresh();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "That source action failed.");
    } finally { setBusyAction(""); }
  }

  async function importOpmlText(text: string) {
    if (!agentId) return;
    const urls = parseOpmlUrls(text);
    if (!urls.length) { setErr("No feed URLs (xmlUrl) found in that OPML."); return; }
    setBusyAction("opml"); setErr(null); setNotice("");
    try {
      const raw: unknown = await apiPostJson(
        "/topics/sources/import-opml", { agent_id: Number(agentId), opml: text, enabled: true });
      const created = countOf(raw, "created");
      const duplicates = countOf(raw, "duplicates");
      const errors = countOf(raw, "errors");
      if (created === null || duplicates === null || errors === null) {
        throw new Error("That import may have run, but its result could not be read. Refresh to check the sources before importing again.");
      }
      const cleaned = cleanRssResults(raw);
      if (cleaned.dropped) setDropped((cur) => cur + cleaned.dropped);
      setRssResults(cleaned.rows);
      setNotice(`OPML import: ${created} added, ${duplicates} already added, ${errors} could not be added.`);
      await refresh();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "That OPML import failed.");
    } finally { setBusyAction(""); }
  }

  async function exportOpml() {
    const { buildOpml } = await import("@/lib/topic-opml");
    const blob = new Blob([buildOpml(sources)], { type: "text/x-opml" });
    const href = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = href;
    link.download = "agentic-feeds.opml";
    link.click();
    URL.revokeObjectURL(href);
  }

  async function topicAction(topic: Topic, action: "draft" | "idea" | "skip" | "restore") {
    if (!agentId) return;
    setBusyAction(`topic-${topic.id}-${action}`); setErr(null); setNotice("");
    try {
      if (action === "draft") {
        const raw: unknown = await apiPostJson(
          `/topics/${topic.id}/draft-post?agent_id=${agentId}`, {});
        const note = isRec(raw) ? str(raw.note, "", 500) : "";
        setNotice(note ? `${note} Topic marked used.`
          : "Draft created in Studio. Topic marked used.");
      } else if (action === "idea") {
        const raw: unknown = await apiPostJson(
          `/topics/${topic.id}/save-idea?agent_id=${agentId}`, {});
        setNotice(isRec(raw) && raw.duplicate === true
          ? "That topic is already on your Ideas board."
          : `Saved “${topic.title.slice(0, 60)}” to Ideas.`);
      } else {
        await apiPostJson(`/topics/${topic.id}/status`,
          { agent_id: Number(agentId), status: action === "skip" ? "skipped" : "new" });
        setNotice(action === "skip" ? "Topic skipped — the agent will not pick it." : "Topic restored to new.");
      }
      await refresh();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "That topic action failed.");
    } finally { setBusyAction(""); }
  }

  async function saveSelectedToIdeas() {
    const ids = Object.entries(selected).filter(([, v]) => v).map(([k]) => Number(k));
    if (!agentId || !ids.length) return;
    setBusyAction("bulk-ideas"); setErr(null); setNotice("");
    try {
      const raw: unknown = await apiPostJson(
        "/topics/bulk-save-ideas", { agent_id: Number(agentId), topic_ids: ids });
      const saved = countOf(raw, "saved");
      if (saved === null) {
        throw new Error("Those topics may have been saved to Ideas, but the result could not be read. Check Ideas before saving again.");
      }
      const duplicates = countOf(raw, "duplicates") ?? 0;
      const failed = countOf(raw, "failed") ?? 0;
      setNotice(`Saved ${saved} topic(s) to Ideas${duplicates ? `, ${duplicates} already there` : ""}${failed ? `, ${failed} failed` : ""}.`);
      clearSelection();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "Could not save those topics to Ideas.");
    } finally { setBusyAction(""); }
  }

  async function trendToTopic(cluster: TrendCluster) {
    if (!agentId) return;
    const title = cluster.sample_titles[0] || cluster.keywords.join(" ");
    setBusyAction("trend"); setErr(null); setNotice("");
    try {
      const raw: unknown = await apiPostJson(
        "/topics/seed", { agent_id: Number(agentId), topics: [title] });
      const inserted = countOf(raw, "inserted");
      if (inserted === null) {
        throw new Error("That trend may have been added, but the result could not be read. Refresh to check the topics.");
      }
      setNotice(inserted
        ? `Trend added as a topic: “${title.slice(0, 70)}”.`
        : "That trend topic already exists.");
      await refresh();
    } catch (e: unknown) {
      setErr(e && typeof e === "object" && "message" in e ? String((e as { message: unknown }).message) : "Could not add that trend.");
    } finally { setBusyAction(""); }
  }

  const healthSummary = feedHealthSummary(sources);
  const visibleSources = sources.filter((src) => {
    if (sourceFilter && feedState(src) !== sourceFilter) return false;
    if (sourceQuery && !String((src.config || {}).url || "").toLowerCase()
      .includes(sourceQuery.toLowerCase())) return false;
    return true;
  });
  const selectedSourceCount = Object.values(selectedSources).filter(Boolean).length;

  const newCount = topics.filter((t) => t.status === "new").length;

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
      <div className="rounded-2xl border border-stroke bg-surface p-5">
        <div className="text-sm text-muted">Topic Sources</div>

        <div className="mt-4 space-y-3">
          <SearchableSelect
            label="Agent"
            value={agentId}
            options={agents.map((a) => ({ value: String(a.id), label: `${a.name} (#${a.id})` }))}
            placeholder={agents.length ? "Type to search agents…" : "No agents yet"}
            onChange={(value) => { setAgentId(value); writeUrlParams({ agent_id: value || null }); setSelected({}); setIngestResults([]); setErr(null); setPage(1); }}
          />

          {agents.length === 0 && !err ? (
            <div className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_10%,transparent)] px-3 py-2 text-sm text-warning">
              No agent exists yet — topics belong to an agent.{" "}
              <Link href="/agents/new" className="underline">Create an agent</Link> first.
            </div>
          ) : null}
          {/* One job at a time: seed, RSS, or sources — previously all three
              boxes stacked into one long column. */}
          <SectionTabs
            keepMounted
            urlTabParam="tab"
            defaultTab="seed"
            tabs={[
              {
                id: "seed",
                label: "Starter topics",
                content: (
          <div className="rounded-xl border border-stroke bg-inset p-3">
            <div className="text-xs text-muted">Starter topics (one per line)</div>
            {seedDraft.restored && !seedText ? (
              <div className="mt-2"><DraftBanner
                onRestore={() => { setSeedText(seedDraft.restored ?? ""); seedDraft.dismissRestored(); }}
                onDiscard={seedDraft.clearDraft} /></div>
            ) : null}
            <textarea
              id="topics-seed-input"
              aria-label="Starter topics (one per line)"
              placeholder={"One topic per line, e.g.\nRisk management basics\nPosition sizing 101"}
              value={seedText}
              onChange={(e) => setSeedText(e.target.value)}
              onKeyDown={(e) => {
                if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && seedText.trim()) { e.preventDefault(); void seedTopics(); }
                else if (e.key === "Escape") e.currentTarget.blur();
              }}
              rows={6}
              className="mt-2 w-full resize-none rounded-xl border border-stroke bg-inset-2 px-3 py-2 text-sm text-foreground outline-none focus:border-stroke-2"
            />
            <p className="mt-1 text-xs text-muted" aria-live="polite">
              {parsePasteList(seedText, { keepHash: true }).length
                ? `${parsePasteList(seedText, { keepHash: true }).length} unique topic(s) ready — duplicates are removed. Ctrl+Enter to save.`
                : "Paste a list — duplicates are removed automatically."}
              {seedDraft.savedAt && seedText.trim() ? " Draft autosaved on this device." : ""}
            </p>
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
          <TopicsRssTab rssUrl={rssUrl} setRssUrl={setRssUrl} rssDraft={rssDraft}
            rssValid={rssValid} rssInvalid={rssInvalid} addRss={addRss}
            ingestRss={ingestRss} importOpmlText={importOpmlText}
            exportOpml={exportOpml}
            hasRssSources={sources.some((src) => src.kind === "rss")}
            loading={loading} agentId={agentId} busyAction={busyAction}
            rssResults={rssResults} ingestResults={ingestResults} />
                ),
              },
              {
                id: "sources",
                label: "Sources",
                count: String(sources.length),
                content: (
          <TopicsSources
            sources={sources}
            visibleSources={visibleSources}
            health={health}
            healthSummary={healthSummary}
            sourceFilter={sourceFilter}
            onSourceFilter={setSourceFilter}
            sourceQuery={sourceQuery}
            onSourceQuery={setSourceQuery}
            selectedSources={selectedSources}
            onSelectedSources={setSelectedSources}
            onToggleSelectedSource={(id) => setSelectedSources((cur) => ({ ...cur, [id]: !cur[id] }))}
            selectedSourceCount={selectedSourceCount}
            busyAction={busyAction}
            loading={loading}
            agentId={agentId}
            onRefresh={() => void refresh()}
            onSourceBulkAction={(action, ids) => void sourceBulkAction(action, ids)}
            onToggleSource={(source) => void toggleSource(source)}
            onDeleteSource={deleteSource}
            onNotice={setNotice}
            onErr={setErr}
          />
                ),
              },
            ]}
          />

          {err ? <div role="alert" className="text-xs text-danger">{err}</div> : null}
          {dropped > 0 ? <div role="status" className="text-xs text-warning">{droppedNote(dropped, "record")}</div> : null}
          {notice ? (
            <div role="status" className="text-xs text-success">
              {notice}{" "}
              <Link href="/studio" className="underline">Studio</Link> ·{" "}
              <Link href="/ideas" className="underline">Ideas</Link>
            </div>
          ) : null}
          <div className="text-xs text-muted">
            Selected: {selectedAgent ? selectedAgent.name : "-"} | Sources: {sources.length} | New topics: {newCount}
          </div>

          {/* Refresh button moved into Sources card above */}
        </div>
      </div>

      <div className="min-w-0 space-y-4">
      <TopicsTrends
        trends={trends}
        trendWindow={trendWindow}
        onTrendWindow={setTrendWindow}
        onRefresh={() => void loadTrends()}
        trendsLoading={trendsLoading}
        trendErr={trendErr}
        agentId={agentId}
        busyAction={busyAction}
        onKeyword={(keyword) => { setQuery(keyword, { immediate: true }); setPage(1); }}
        onAdd={(cluster) => void trendToTopic(cluster)}
      />
      <div className="rounded-2xl border border-stroke bg-surface">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-stroke px-5 py-4 text-sm text-foreground/70">
          <div className="flex items-center gap-3">
            <span>Topics ({filteredTopics.length}{filteredTopics.length !== topics.length ? ` of ${topics.length}` : ""})</span>
            <span className="text-xs text-muted">new: {newCount}</span>
            {selectedCount ? <span className="text-xs text-muted">selected: {selectedCount}</span> : null}
          </div>
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <input type="search" value={query} aria-label="Search topics"
              placeholder="Search title, URL, status… (Esc clears)"
              onChange={(e) => { setQuery(e.target.value); setPage(1); }}
              onKeyDown={filterInputKeys(() => setPage(1), () => { setQuery("", { immediate: true }); setPage(1); })}
              className="min-h-11 w-52 max-w-full rounded-lg border border-stroke bg-inset px-3 py-1 text-sm text-foreground" />
            <label className="sr-only" htmlFor="topics-status-filter">Filter by status</label>
            <select id="topics-status-filter" value={statusFilter}
              onChange={(e) => { setStatusFilter(e.target.value as typeof statusFilter); setPage(1); }}
              className="min-h-11 rounded-lg border border-stroke bg-inset px-2 py-1 text-xs text-foreground">
              <option value="">All statuses</option>
              {statusFilter && !statuses.includes(statusFilter)
                ? <option value={statusFilter}>{statusFilter}</option> : null}
              {statuses.map((status) => <option key={status} value={status}>{status}</option>)}
            </select>
            {columns.control}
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
              onClick={() => void saveSelectedToIdeas()}
              disabled={loading || !agentId || selectedCount === 0 || Boolean(busyAction)}
              className="min-w-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 hover:bg-surface-2 disabled:opacity-60"
            >
              {busyAction === "bulk-ideas" ? "Saving…" : "Save selected to Ideas"}
            </button>
            <button
              type="button"
              onClick={deleteSelected}
              disabled={loading || !agentId || selectedCount === 0}
              className="min-w-11 rounded-lg border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] px-3 py-1 text-xs text-danger hover:bg-[color-mix(in_srgb,var(--danger)_14%,transparent)] disabled:opacity-60"
            >
              Delete selected
            </button>
          </div>
        </div>
        <div>
          <table className="w-full table-fixed text-left text-sm">
            <caption className="sr-only">Topics. Activate a column heading to sort.</caption>
            <thead className="text-xs text-muted-2">
              <tr>
                <th scope="col" className="w-10 px-2 py-3 font-medium"><span className="sr-only">Select</span></th>
                <SortHeader label="Title" active={sortKey === "title"} dir={sortDir} onSort={() => toggleSort("title")} />
                {columns.visible("status") ? (
                  <SortHeader label="Status" className="w-20" active={sortKey === "status"} dir={sortDir} onSort={() => toggleSort("status")} />
                ) : null}
                {columns.visible("published") ? (
                  <SortHeader label="Published" className="hidden w-36 2xl:table-cell" active={sortKey === "published"} dir={sortDir} onSort={() => toggleSort("published")} />
                ) : null}
                <th scope="col" className="w-48 px-3 py-3 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stroke">
              {visibleTopics.map((t) => (
                <tr key={t.id} className="text-foreground/80">
                  <td data-label="Selected" className="px-3 py-4">
                    <label className="flex min-h-11 min-w-11 shrink-0 cursor-pointer items-center justify-center">
                      <input
                        type="checkbox"
                        aria-label={`Select topic: ${t.title}`}
                        checked={Boolean(selected[t.id])}
                        onChange={() => toggleOne(t.id)}
                      />
                    </label>
                  </td>
                  <td data-label="Title" className="px-3 py-4">
                    <div className="break-words text-sm text-foreground/85">{t.title}</div>
                    {t.url ? (
                      <div className="mt-1 truncate font-mono text-xs text-muted">
                        {t.url}
                      </div>
                    ) : null}
                  </td>
                  {columns.visible("status") ? (
                    <td data-label="Status" className="px-3 py-4 text-xs text-muted">{t.status}</td>
                  ) : null}
                  {columns.visible("published") ? (
                    <td data-label="Published" className="hidden px-3 py-4 text-xs text-muted 2xl:table-cell">
                      {t.published_at ? new Date(t.published_at).toLocaleString() : "-"}
                    </td>
                  ) : null}
                  <td data-label="Actions" className="px-3 py-4">
                    <div className="flex flex-wrap gap-1.5">
                    <button type="button"
                      onClick={() => void topicAction(t, "draft")}
                      disabled={Boolean(busyAction) || !agentId}
                      title="Create a draft post in Studio (nothing publishes)"
                      className="min-h-11 rounded-lg border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] px-3 py-1 text-xs text-success disabled:opacity-60">
                      {busyAction === `topic-${t.id}-draft` ? "Drafting…" : "Draft post"}
                    </button>
                    <button type="button"
                      onClick={() => void topicAction(t, "idea")}
                      disabled={Boolean(busyAction) || !agentId}
                      className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 disabled:opacity-60">
                      Save idea
                    </button>
                    {t.status === "skipped" ? (
                      <button type="button" onClick={() => void topicAction(t, "restore")}
                        disabled={Boolean(busyAction) || !agentId}
                        className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 disabled:opacity-60">
                        Restore
                      </button>
                    ) : t.status === "new" ? (
                      <button type="button" onClick={() => void topicAction(t, "skip")}
                        disabled={Boolean(busyAction) || !agentId}
                        title="The agent will not pick this topic"
                        className="min-h-11 rounded-lg border border-stroke bg-surface px-3 py-1 text-xs text-foreground/75 disabled:opacity-60">
                        Skip
                      </button>
                    ) : null}
                    <button
                      type="button"
                      onClick={() => deleteOne(t.id)}
                      disabled={loading || !agentId}
                      className="min-w-11 rounded-lg border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] px-3 py-1 text-xs text-danger hover:bg-[color-mix(in_srgb,var(--danger)_14%,transparent)] disabled:opacity-60"
                    >
                      Delete
                    </button>
                    </div>
                  </td>
                </tr>
              ))}
              {filteredTopics.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-5 py-10 text-sm text-muted">
                    {topics.length
                      ? <>No topics match this search/filter. <button type="button" className="min-h-11 underline" onClick={() => {
                                setQueryLocal(""); setStatusLocal("");
                                writeUrlParams({ q: null, status: null });
                              }}>Clear search and filter</button></>
                      : <>No topics yet.{" "}
                          <button type="button" className="inline-flex min-h-11 items-center font-medium text-foreground underline"
                            onClick={() => {
                              // Wave 56: one click from empty to typing —
                              // open the Starter tab if another tab is
                              // showing, then scroll + focus its input.
                              const input = document.getElementById("topics-seed-input");
                              if (input && input.offsetParent === null) {
                                [...document.querySelectorAll<HTMLElement>('[role="tab"]')]
                                  .find((tab) => tab.textContent?.startsWith("Starter topics"))?.click();
                              }
                              window.setTimeout(() => {
                                const el = document.getElementById("topics-seed-input");
                                if (el) scrollIntoViewSafe(el, { block: "center" });
                                el?.focus({ preventScroll: true });
                              }, 60);
                            }}>
                            Add starter topics
                          </button>{" "}
                          or an RSS feed above, then fetch topics.</>}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
        <Pager page={pageData.page} totalPages={pageData.totalPages} from={pageData.from}
          to={pageData.to} total={pageData.total} pageSize={pageSize}
          onPage={setPage} onPageSize={setPageSize} />
      </div>
      </div>
      <ToastStack toasts={toasts} dismiss={dismiss} pause={pauseToast} resume={resumeToast} />
    </div>
  );
}
