"use client";

import { useState, type Dispatch, type SetStateAction } from "react";
import { apiDeleteJson, apiPatchJson, apiPostJson } from "@/lib/api";
import { SearchableSelect } from "@/components/FormKit";
import { ErrorRetry } from "@/components/Skeleton";

/**
 * Wave 113: Growth's below-the-fold sections (Comment-to-DM +
 * Competitor tracking) split out of GrowthClient and lazy-loaded
 * (next/dynamic, ssr:false in GrowthClient) so /growth and /team
 * sync JS carries the Team section first. Data fetching, cleaning
 * and the shared act()/load() helpers stay in GrowthClient; these
 * sections receive plain props and own only their form-local state
 * (keyword/DM text, competitor id/label). Behaviour is unchanged.
 */
export type Agent = { id: number; name: string; dm_automation_enabled?: boolean };
export type DmStatus = {
  enabled: boolean;
  capability: { capable: boolean; permission: string | null; reason: string };
  keywords: { id: number; keyword: string; reply_text: string; dm_text: string; active: boolean }[];
  attempts: { id: number; keyword: string; status: string; detail: string; created_at: string }[];
};
export type Competitor = {
  id: number; label: string; platform_page_id: string; last_status: string;
  last_status_detail: string; last_checked_at: string | null;
  latest: null | { status: string; fan_count: number | null; followers_count: number | null;
    talking_about_count: number | null; engagement: Record<string, number | string | null> };
  history: { captured_at: string; followers_count: number | null; fan_count: number | null }[];
  growth?: {
    snapshots: number; measured: boolean;
    followers_delta: number | null; followers_delta_pct: number | null;
    span_days: number | null; followers_per_day: number | null;
    stale: boolean; latest_captured_at: string | null;
  };
};
export type Competitors = { competitors: Competitor[];
  own_pages: { page_id: number; label: string; fan_count: number | null; followers_count: number | null }[] };

const fmt = (n: number | null | undefined) =>
  (typeof n !== "number" || !Number.isFinite(n) ? "—" : n.toLocaleString());

type Act = (fn: () => Promise<unknown>, ok: string) => Promise<void>;

export function GrowthDmSection({ agents, agentId, setAgentId, dm, dmError, readOnly, act, loadDm }: {
  agents: Agent[];
  agentId: number | null;
  setAgentId: Dispatch<SetStateAction<number | null>>;
  dm: DmStatus | null;
  dmError: string;
  readOnly: boolean;
  act: Act;
  loadDm: (id: number) => Promise<void>;
}) {
  const [keyword, setKeyword] = useState("");
  const [dmText, setDmText] = useState("");
  return (
    <section className="panel space-y-4">
      <h2 className="font-semibold">Comment-to-DM automation</h2>
      <p className="text-sm text-muted">
        When someone comments your keyword, the agent DMs them your text — only through Meta&apos;s
        official messaging API, only when the Page token verifiably carries a messaging permission,
        and only after the self-judge passes. It is OFF by default per agent. Blocked attempts are
        logged below, never faked.
      </p>
      <SearchableSelect label="Agent" value={agentId ? String(agentId) : ""}
        options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
        placeholder={agents.length ? "Type to search agents…" : "No agents yet"}
        onChange={(v) => setAgentId(Number(v) || null)} />
      {dm ? (
        <>
          <p className={`text-sm ${dm.capability.capable ? "text-success" : "text-warning"}`}>
            {dm.capability.capable ? "Ready: " : "Not sendable yet: "}{dm.capability.reason}
          </p>
          <label className="flex min-h-11 items-center gap-3 text-sm">
            <input type="checkbox" checked={dm.enabled} disabled={readOnly}
              onChange={(e) => void act(() => apiPatchJson(`/dm-automation/agents/${agentId}`, { enabled: e.target.checked }),
                e.target.checked ? "DM automation ON (still permission-gated)." : "DM automation OFF.")} />
            Enable DM automation for this agent
          </label>
          {dm.keywords.length ? (
            <ul className="space-y-2 text-sm">
              {dm.keywords.map((k) => (
                <li key={k.id} className="flex flex-wrap items-center gap-2">
                  <span className="min-w-0 flex-1 break-words">
                    <strong>{k.keyword}</strong> → {k.dm_text || "(no DM text — matches will be blocked)"}
                    {k.active ? "" : " (paused)"}
                  </span>
                  <button type="button" className="action" disabled={readOnly}
                    aria-label={(k.active ? "Pause keyword " : "Resume keyword ") + k.keyword}
                    onClick={() => void act(
                      () => apiPatchJson(`/manual/keywords/${k.id}`, { active: !k.active }),
                      k.active ? `Keyword ${k.keyword} paused.` : `Keyword ${k.keyword} active again.`)}>
                    {k.active ? "Pause" : "Resume"}
                  </button>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-muted">No keyword yet. Add one below, e.g. GUIDE.</p>}
          {(() => {
            const word = keyword.trim().toUpperCase();
            const keywordValid = /^[A-Z0-9]{2,12}$/.test(word);
            const links = (dmText.match(/https?:\/\/|www\./gi) || []).length;
            const dmValid = dmText.trim().length > 0 && dmText.trim().length <= 1000 && links <= 1;
            const existing = dm.keywords.find((k) => k.keyword === word);
            return (
              <>
                <div className="grid gap-2 sm:grid-cols-3">
                  <label className="text-sm">Keyword (one word, 2–12 letters/digits)
                    <input className="field mt-1" value={keyword}
                      aria-invalid={keyword.length > 0 && !keywordValid}
                      onChange={(e) => setKeyword(e.target.value.toUpperCase())}
                      placeholder="GUIDE" /></label>
                  <label className="text-sm sm:col-span-2">
                    DM text (one link allowed) · {dmText.trim().length}/1000
                    <input className="field mt-1" value={dmText}
                      aria-invalid={dmText.length > 0 && !dmValid}
                      onChange={(e) => setDmText(e.target.value)}
                      placeholder="Here is your guide: https://…" /></label>
                </div>
                {keyword.length > 0 && !keywordValid ? (
                  <p role="alert" className="text-sm text-danger">
                    Keyword must be one word of 2–12 letters or digits — commenters type it exactly.
                  </p>
                ) : null}
                {links > 1 ? (
                  <p role="alert" className="text-sm text-danger">
                    DM text has {links} links — keep one; extra links are blocked as spam-like.
                  </p>
                ) : null}
                {dmText.trim().length > 1000 ? (
                  <p role="alert" className="text-sm text-danger">
                    DM text is over 1000 characters and would be blocked — shorten it.
                  </p>
                ) : null}
                {existing ? (
                  <p role="status" className="text-sm text-warning">
                    {word} already exists{existing.active ? "" : " (paused)"} — saving
                    updates its DM text and reactivates it, it does not create a second keyword.
                  </p>
                ) : null}
                <button type="button" className="action action-primary"
                  disabled={readOnly || !agentId || !keywordValid || !dmValid}
                  onClick={() => void act(() => apiPostJson("/manual/keywords",
                    { agent_id: agentId, keyword: word, dm_text: dmText.trim(), reply_text: "Sent! Check your DMs." }),
                    "Keyword saved.").then(() => { setKeyword(""); setDmText(""); })}>
                  {existing ? "Update keyword" : "Save keyword"}</button>
              </>
            );
          })()}
          {dm.attempts.length ? (
            <ul className="space-y-1 text-sm text-muted">
              {dm.attempts.map((a) => <li key={a.id}>{a.keyword}: <strong>{a.status}</strong> — {a.detail}</li>)}
            </ul>
          ) : null}
        </>
      ) : dmError ? (
        <ErrorRetry message={dmError} retryLabel="Reload DM status"
          onRetry={() => { if (agentId) void loadDm(agentId); }} />
      ) : <p className="text-sm text-muted">{agents.length ? "Loading DM status…" : "Create an agent first."}</p>}
    </section>
  );
}

export function GrowthCompetitorSection({ competitors, setCompetitors, competitorError, readOnly, act, load, undoable, setError }: {
  competitors: Competitors | null;
  setCompetitors: Dispatch<SetStateAction<Competitors | null>>;
  competitorError: string;
  readOnly: boolean;
  act: Act;
  load: () => Promise<void>;
  undoable: (message: string, commit: () => void, undo: () => void) => void;
  setError: Dispatch<SetStateAction<string>>;
}) {
  const [competitorId, setCompetitorId] = useState("");
  const [competitorLabel, setCompetitorLabel] = useState("");
  return (
    <section className="panel space-y-4">
      <h2 className="font-semibold">Competitor tracking</h2>
      <p className="text-sm text-muted">
        Public metrics from Meta&apos;s official API, refreshed about daily. Reading Pages you do not
        manage needs Meta&apos;s “Page Public Content Access” approval — until then a competitor shows
        as blocked with the exact reason instead of invented numbers.
      </p>
      {competitorError ? (
        <ErrorRetry message={competitorError} retryLabel="Reload competitors"
          onRetry={() => void load()} />
      ) : null}
      {competitors?.own_pages.length ? (
        <p className="text-sm">Your Pages: {competitors.own_pages.map((p) =>
          `${p.label} — ${fmt(p.followers_count ?? p.fan_count)} followers`).join(" · ")}</p>
      ) : null}
      {competitors?.competitors.length ? (
        <ul className="space-y-3">
          {competitors.competitors.map((c) => (
            <li key={c.id} className="rounded-xl border border-stroke p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="break-all">{c.label}</strong>
                <span className="status-pill">{c.last_status.replaceAll("_", " ")}</span>
              </div>
              {c.latest?.status === "ok" ? (
                <p className="mt-1 text-muted">
                  {fmt(c.latest.followers_count ?? c.latest.fan_count)} followers ·{" "}
                  {fmt(c.latest.talking_about_count)} talking about · avg reactions{" "}
                  {String(c.latest.engagement.avg_reactions ?? "—")} · avg comments{" "}
                  {String(c.latest.engagement.avg_comments ?? "—")}
                  {c.history.length > 1 ? ` · ${c.history.length} snapshots` : ""}
                  {c.growth?.measured && c.growth.followers_delta != null ? (
                    <>
                      {" "}· {c.growth.followers_delta >= 0 ? "+" : ""}
                      {c.growth.followers_delta.toLocaleString()} followers
                      {c.growth.followers_delta_pct != null
                        ? ` (${c.growth.followers_delta_pct >= 0 ? "+" : ""}${c.growth.followers_delta_pct}%)`
                        : ""}
                      {c.growth.span_days != null ? ` over ${c.growth.span_days} days` : ""}
                      {c.growth.followers_per_day != null
                        ? ` · ${c.growth.followers_per_day >= 0 ? "+" : ""}${c.growth.followers_per_day}/day`
                        : ""}
                    </>
                  ) : c.history.length === 1 ? " · growth needs a second snapshot" : ""}
                  {c.growth?.stale ? " · stale — refresh to update" : ""}
                </p>
              ) : <p className="mt-1 text-warning">{c.last_status_detail || "Not checked yet."}</p>}
              <div className="mt-2 flex gap-2">
                <button type="button" className="action" disabled={readOnly}
                  onClick={() => void act(() => apiPostJson(`/competitors/${c.id}/refresh`, {}), "Competitor refreshed.")}>Refresh now</button>
                <button type="button" className="action" disabled={readOnly}
                  onClick={() => {
                    // Wave 17: optimistic remove + toast Undo.
                    const snapshot = competitors;
                    setCompetitors((cur) => cur
                      ? { ...cur, competitors: cur.competitors.filter((row) => row.id !== c.id) }
                      : cur);
                    undoable(
                      `Competitor “${c.label}” removed.`,
                      () => {
                        void apiDeleteJson(`/competitors/${c.id}`)
                          .then(() => load())
                          .catch((e) => {
                            setCompetitors(snapshot);
                            setError(e instanceof Error ? e.message : "Could not remove that competitor.");
                          });
                      },
                      () => setCompetitors(snapshot),
                    );
                  }}>Remove</button>
              </div>
            </li>
          ))}
        </ul>
      ) : competitorError ? null : <p className="text-sm text-muted">No competitors tracked yet. Add a Facebook Page below to watch how its posts perform.</p>}
      <div className="grid gap-2 sm:grid-cols-3">
        <label className="text-sm">Competitor Facebook Page ID (numeric)
          <input className="field mt-1" inputMode="numeric" value={competitorId}
            onChange={(e) => setCompetitorId(e.target.value.replace(/\D/g, ""))} placeholder="1234567890" /></label>
        <label className="text-sm">Label (optional)
          <input className="field mt-1" value={competitorLabel} onChange={(e) => setCompetitorLabel(e.target.value)} /></label>
        <div className="flex items-end">
          <button type="button" className="action action-primary" disabled={readOnly || !competitorId}
            onClick={() => void act(() => apiPostJson("/competitors",
              { platform_page_id: competitorId, label: competitorLabel }), "Competitor added and checked.")}>
            Track competitor</button>
        </div>
      </div>
    </section>
  );
}
