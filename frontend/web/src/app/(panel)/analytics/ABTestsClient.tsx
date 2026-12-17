"use client";

import { useState, type FormEvent } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import { EmptyState } from "@/components/EmptyState";

export type ABVariant = {
  template_key: string;
  samples: number;
  samples_needed: number;
  mean_engagement_rate: number | null;
  mean_engagement_points: number | null;
  total_impressions: number;
};

export type ABTest = {
  id: number;
  agent_id: number | null;
  niche: string;
  topic: string | null;
  kind: string;
  kind_label?: string;
  template_a: string;
  template_b: string;
  status: string;
  winner: string | null;
  winner_margin_pct: number | null;
  samples_a: number;
  samples_b: number;
  explanation?: string;
  can_decide?: boolean;
  variants?: { a: ABVariant; b: ABVariant };
};

type ABResult = {
  id: number;
  template_key: string;
  post_id: number | null;
  impressions: number;
  engagement_rate: number;
  engagement_points: number;
  recorded_at: string | null;
};

const KIND_OPTIONS = [
  { value: "caption_template", label: "Caption style" },
  { value: "carousel_cover", label: "Carousel cover" },
  { value: "template", label: "Design template" },
];

const pct = (rate: number | null | undefined) =>
  rate == null ? "no view count yet" : `${(rate * 100).toFixed(2)}% of viewers reacted`;

function VariantLine({ label, variant, fallbackKey, fallbackSamples }: {
  label: string; variant?: ABVariant; fallbackKey: string; fallbackSamples: number;
}) {
  const samples = variant?.samples ?? fallbackSamples;
  return (
    <div className="min-w-0 rounded-xl border border-stroke bg-surface p-3">
      <div className="text-xs font-medium uppercase tracking-wide text-muted-2">{label}</div>
      <div className="mt-1 break-words font-mono text-sm text-foreground">{variant?.template_key ?? fallbackKey}</div>
      <div className="mt-1 text-xs text-muted">
        {samples} measured post{samples === 1 ? "" : "s"}
        {variant && variant.samples_needed > 0 ? ` · needs ${variant.samples_needed} more` : ""}
        {variant?.mean_engagement_points != null
          ? ` · average ${variant.mean_engagement_points.toFixed(1)} engagement points` : ""}
        {variant ? ` · ${pct(variant.mean_engagement_rate)}` : ""}
      </div>
    </div>
  );
}

export function ABTestsClient({ agents, initialTests, agentFilter, knownTemplates, timezone }: {
  agents: { id: number; name: string; niche?: string }[];
  initialTests: ABTest[];
  agentFilter: string;
  knownTemplates: string[];
  timezone: string;
}) {
  const [tests, setTests] = useState<ABTest[]>(initialTests);
  const [agentId, setAgentId] = useState(agentFilter || (agents[0] ? String(agents[0].id) : ""));
  const [niche, setNiche] = useState("");
  const [kind, setKind] = useState(KIND_OPTIONS[0].value);
  const [templateA, setTemplateA] = useState("");
  const [templateB, setTemplateB] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [openResults, setOpenResults] = useState<number | null>(null);
  const [results, setResults] = useState<Record<number, ABResult[]>>({});

  const listPath = agentFilter ? `/ab/tests?agent_id=${encodeURIComponent(agentFilter)}` : "/ab/tests";

  async function refresh() {
    const data = await apiGetJson<{ tests: ABTest[] }>(listPath);
    setTests(data.tests || []);
  }

  async function run(label: string, action: () => Promise<string>) {
    setBusy(label); setError(null); setNotice(null);
    try {
      setNotice(await action());
    } catch (e) {
      setError(e instanceof Error ? e.message : "That could not be completed. Try again.");
    } finally {
      setBusy(null);
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    await run("create", async () => {
      await apiPostJson("/ab/tests", {
        agent_id: Number(agentId), niche: niche.trim(), kind,
        template_a: templateA.trim(), template_b: templateB.trim(),
      });
      setTemplateA(""); setTemplateB("");
      await refresh();
      return "Comparison started. It only measures posts that get published — it never publishes anything itself.";
    });
  }

  const decide = (test: ABTest) => run(`decide-${test.id}`, async () => {
    const data = await apiPostJson<{ test: ABTest }>(`/ab/tests/${test.id}/decide`, {});
    await refresh();
    return data.test.explanation || "Checked for a winner using the latest measured posts.";
  });

  const sync = () => run("sync", async () => {
    const data = await apiPostJson<{ results_created: number; results_updated: number }>("/ab/sync", {});
    await refresh();
    return `Results refreshed: ${data.results_created} new and ${data.results_updated} updated measured post(s).`;
  });

  const toggleResults = (test: ABTest) => {
    if (openResults === test.id) { setOpenResults(null); return; }
    setOpenResults(test.id);
    if (!results[test.id]) {
      void run(`results-${test.id}`, async () => {
        const data = await apiGetJson<{ results: ABResult[] }>(`/ab/tests/${test.id}`);
        setResults((prev) => ({ ...prev, [test.id]: data.results || [] }));
        return "";
      });
    }
  };

  return (
    <div className="space-y-4">
      <div aria-live="polite">
        {notice ? <p className="rounded-xl border border-emerald-400/30 bg-emerald-400/10 p-3 text-sm text-success">{notice}</p> : null}
        {error ? <p role="alert" className="rounded-xl border border-rose-300/30 bg-rose-300/10 p-3 text-sm text-danger">{error}</p> : null}
      </div>

      <form onSubmit={create} className="rounded-2xl border border-stroke bg-surface p-5">
        <h3 className="text-base font-semibold text-foreground">Compare two options (A/B test)</h3>
        <p className="mt-1 text-sm text-muted">
          Pick two caption styles, carousel covers, or design templates. Once each has at least
          3 measured posts and one leads by 10% or more, it is named the winner.
          This never publishes anything or changes approvals.
        </p>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="text-sm text-muted">
            Agent
            <select required value={agentId} onChange={(e) => setAgentId(e.target.value)} className="field mt-1">
              <option value="" disabled>Choose an agent</option>
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
          </label>
          <label className="text-sm text-muted">
            What are you comparing?
            <select value={kind} onChange={(e) => setKind(e.target.value)} className="field mt-1">
              {KIND_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
            </select>
          </label>
          <label className="text-sm text-muted sm:col-span-2">
            Topic area
            <input required maxLength={255} value={niche} onChange={(e) => setNiche(e.target.value)}
              placeholder="For example: budget meals" className="field mt-1" />
          </label>
          <label className="text-sm text-muted">
            Option A
            <input required maxLength={128} value={templateA} onChange={(e) => setTemplateA(e.target.value)}
              placeholder="Template name, exactly as used on posts" list="ab-known-templates" className="field mt-1" />
          </label>
          <label className="text-sm text-muted">
            Option B
            <input required maxLength={128} value={templateB} onChange={(e) => setTemplateB(e.target.value)}
              placeholder="A different template name" list="ab-known-templates" className="field mt-1" />
          </label>
          <datalist id="ab-known-templates">
            {knownTemplates.map((t) => <option key={t} value={t} />)}
          </datalist>
        </div>
        {agents.length === 0 ? (
          <p className="mt-3 text-sm text-muted">Create an agent first — a comparison belongs to one agent.</p>
        ) : null}
        <div className="mt-4 flex flex-wrap gap-2">
          <button type="submit" disabled={busy !== null || agents.length === 0} className="action action-primary">
            {busy === "create" ? "Starting…" : "Start comparison"}
          </button>
          <button type="button" disabled={busy !== null} onClick={() => void sync()} className="action">
            {busy === "sync" ? "Refreshing…" : "Refresh measured results"}
          </button>
        </div>
      </form>

      {tests.length === 0 ? (
        <EmptyState compact icon="chart" title="No comparisons yet"
          message="Start one above. Results appear only after posts using each option are published and their numbers are refreshed." />
      ) : tests.map((test) => (
        <article key={test.id} className="rounded-2xl border border-stroke bg-surface p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="min-w-0 break-words font-medium text-foreground">
              {test.niche} · {test.kind_label || KIND_OPTIONS.find((o) => o.value === test.kind)?.label || test.kind}
            </h3>
            <span className="status-pill">{test.status === "decided" ? "Winner decided" : "Still collecting"}</span>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <VariantLine label="Option A" variant={test.variants?.a} fallbackKey={test.template_a} fallbackSamples={test.samples_a} />
            <VariantLine label="Option B" variant={test.variants?.b} fallbackKey={test.template_b} fallbackSamples={test.samples_b} />
          </div>
          <p className="mt-3 text-sm text-muted">
            {test.explanation || (test.status === "decided" && test.winner
              ? `“${test.winner}” won${test.winner_margin_pct != null ? ` by ${Number(test.winner_margin_pct).toFixed(1)}%` : ""}.`
              : "Awaiting metrics — no winner yet.")}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" disabled={busy !== null || test.status === "decided"}
              onClick={() => void decide(test)} className="action">
              {busy === `decide-${test.id}` ? "Checking…" : test.status === "decided" ? "Winner already decided" : "Check for a winner"}
            </button>
            <button type="button" aria-expanded={openResults === test.id}
              onClick={() => toggleResults(test)} className="action">
              {openResults === test.id ? "Hide measured posts" : "See measured posts"}
            </button>
          </div>
          {openResults === test.id ? (
            <div className="mt-3">
              {busy === `results-${test.id}` ? <p className="text-sm text-muted">Loading measured posts…</p>
                : (results[test.id] || []).length === 0
                  ? <p className="text-sm text-muted">No measured posts yet. Publish posts using each option, refresh analytics, then refresh results here.</p>
                  : (
                    <ul className="divide-y divide-stroke text-sm">
                      {(results[test.id] || []).map((r) => (
                        <li key={r.id} className="flex flex-wrap justify-between gap-2 py-2 text-muted">
                          <span className="min-w-0 break-words">
                            <span className="font-mono text-foreground">{r.template_key}</span>
                            {r.post_id ? ` · post ${r.post_id}` : ""}
                          </span>
                          <span>{r.engagement_points} points · {pct(r.impressions ? r.engagement_rate : null)}
                            {r.recorded_at ? ` · ${formatWhen(r.recorded_at, timezone)}` : ""}</span>
                        </li>
                      ))}
                    </ul>
                  )}
            </div>
          ) : null}
        </article>
      ))}
    </div>
  );
}
