"use client";

import { useState, type FormEvent } from "react";
import { apiGetJson, apiPostJson } from "@/lib/api";
import { formatWhen } from "@/lib/display-time";
import { EmptyState } from "@/components/EmptyState";
import { SearchableSelect } from "@/components/FormKit";
import { bool, cleanRows, droppedNote, idNum, isRec, num, numOrNull, str } from "@/lib/api-shape";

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
  rate == null || !Number.isFinite(rate) ? "no view count yet" : `${(rate * 100).toFixed(2)}% of viewers reacted`;

/** Wave 66: bad test/result rows are dropped and counted. */
function cleanVariant(v: unknown): ABVariant | undefined {
  if (!isRec(v)) return undefined;
  return {
    template_key: str(v.template_key, "", 120),
    samples: Math.max(0, num(v.samples, 0)),
    samples_needed: Math.max(0, num(v.samples_needed, 0)),
    mean_engagement_rate: numOrNull(v.mean_engagement_rate),
    mean_engagement_points: numOrNull(v.mean_engagement_points),
    total_impressions: Math.max(0, num(v.total_impressions, 0)),
  };
}

function cleanTests(raw: unknown): { rows: ABTest[]; dropped: number } {
  return cleanRows<ABTest>(raw, (row) => {
    const id = idNum(row.id);
    if (id === null) return null;
    const variants = isRec(row.variants)
      ? { a: cleanVariant(row.variants.a), b: cleanVariant(row.variants.b) } : null;
    const opt = (v: unknown, max = 500) => (typeof v === "string" ? v.slice(0, max) : null);
    return {
      id, agent_id: idNum(row.agent_id),
      niche: str(row.niche, "", 200), topic: opt(row.topic),
      kind: str(row.kind, "", 80), kind_label: str(row.kind_label, "", 120) || undefined,
      template_a: str(row.template_a, "", 120), template_b: str(row.template_b, "", 120),
      status: str(row.status, "", 60), winner: opt(row.winner, 120),
      winner_margin_pct: numOrNull(row.winner_margin_pct),
      samples_a: Math.max(0, num(row.samples_a, 0)),
      samples_b: Math.max(0, num(row.samples_b, 0)),
      explanation: str(row.explanation, "", 2000) || undefined,
      can_decide: bool(row.can_decide),
      variants: variants?.a && variants?.b ? { a: variants.a, b: variants.b } : undefined,
    };
  }, (t) => t.id);
}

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
  const [testsDropped, setTestsDropped] = useState(0);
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
    const data = await apiGetJson<unknown>(listPath);
    if (!isRec(data) || !Array.isArray(data.tests)) {
      throw new Error("Comparisons came back in an unexpected shape, so none are shown. Try again in a moment.");
    }
    const cleaned = cleanTests(data.tests);
    setTests(cleaned.rows);
    setTestsDropped(cleaned.dropped);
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
    const data = await apiPostJson<unknown>(`/ab/tests/${test.id}/decide`, {});
    await refresh();
    const explanation = isRec(data) && isRec(data.test)
      ? str(data.test.explanation, "", 2000) : "";
    return explanation || "Checked for a winner using the latest measured posts.";
  });

  const sync = () => run("sync", async () => {
    const data = await apiPostJson<unknown>("/ab/sync", {});
    await refresh();
    const out = isRec(data) ? data : {};
    return `Results refreshed: ${Math.max(0, num(out.results_created, 0))} new and ${Math.max(0, num(out.results_updated, 0))} updated measured post(s).`;
  });

  const toggleResults = (test: ABTest) => {
    if (openResults === test.id) { setOpenResults(null); return; }
    setOpenResults(test.id);
    if (!results[test.id]) {
      void run(`results-${test.id}`, async () => {
        const data = await apiGetJson<unknown>(`/ab/tests/${test.id}`);
        if (!isRec(data) || !Array.isArray(data.results)) {
          throw new Error("Results came back in an unexpected shape, so none are shown. Try again in a moment.");
        }
        const cleaned = cleanRows<ABResult>(data.results, (row) => {
          const id = idNum(row.id);
          if (id === null) return null;
          return {
            id, template_key: str(row.template_key, "", 120),
            post_id: idNum(row.post_id),
            impressions: Math.max(0, num(row.impressions, 0)),
            engagement_rate: num(row.engagement_rate, 0),
            engagement_points: num(row.engagement_points, 0),
            recorded_at: typeof row.recorded_at === "string" ? row.recorded_at.slice(0, 80) : null,
          };
        }, (r) => r.id);
        setResults((prev) => ({ ...prev, [test.id]: cleaned.rows }));
        return "";
      });
    }
  };

  return (
    <div className="space-y-4">
      <div aria-live="polite">
        {notice ? <p className="rounded-xl border border-[color-mix(in_srgb,var(--success)_35%,transparent)] bg-[color-mix(in_srgb,var(--success)_10%,transparent)] p-3 text-sm text-success">{notice}</p> : null}
        {error ? <p role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--danger)_38%,transparent)] bg-[color-mix(in_srgb,var(--danger)_9%,transparent)] p-3 text-sm text-danger">{error}</p> : null}
        {testsDropped > 0 ? (
          <p role="alert" className="rounded-xl border border-[color-mix(in_srgb,var(--warning)_40%,transparent)] bg-[color-mix(in_srgb,var(--warning)_9%,transparent)] p-3 text-sm text-warning">
            {droppedNote(testsDropped, "comparison")}{" "}
            <button type="button" className="underline" onClick={() => void run("refresh", async () => { await refresh(); return ""; })}>
              Try again
            </button>
          </p>
        ) : null}
      </div>

      <form onSubmit={create} className="rounded-2xl border border-stroke bg-surface p-5">
        <h3 className="text-base font-semibold text-foreground">Compare two options (A/B test)</h3>
        <p className="mt-1 text-sm text-muted">
          Pick two caption styles, carousel covers, or design templates. Once each has at least
          3 measured posts and one leads by 10% or more, it is named the winner.
          This never publishes anything or changes approvals.
        </p>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <SearchableSelect label="Agent" value={agentId}
            options={agents.map((a) => ({ value: String(a.id), label: a.name }))}
            placeholder="Choose an agent" onChange={setAgentId} />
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
