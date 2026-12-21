"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { QuotaBar } from "@/components/QuotaBar";
import { apiGetJson } from "@/lib/api";
import { droppedNote } from "@/lib/api-shape";
import {
  GATEWAY_STATUS_LABELS,
  cleanResilienceData,
  agoText,
  cacheDbRows,
  cacheRows,
  clampPct,
  durationText,
  latencyText,
  outcomeRows,
  providerRows,
  queueKindRows,
  quotaBarQuota,
  rateText,
  resilienceVerdict,
  resetLine,
  selectionLabel,
  sourceLabel,
  type ResilienceData,
} from "@/lib/resilience-ux";

/**
 * Wave 38: renders GET /account/ai-settings/resilience (Wave 36) —
 * the provider fallback chain generation will actually use, today's
 * quota (via the shared QuotaBar), gateway queue health/limits, and
 * for admin sessions the provider attempt metrics + AI-cache hit
 * rates. Null rates render as "no data yet", never 0%; a failed
 * check says so and keeps any older numbers clearly labelled.
 */

function Bar({
  label, pct, tone, valueText,
}: { label: string; pct: number; tone: string; valueText: string }) {
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clampPct(pct))}
      aria-valuetext={valueText}
      className="h-2 overflow-hidden rounded-full bg-inset"
    >
      <div className={`h-full rounded-full ${tone}`} style={{ width: `${clampPct(pct)}%` }} />
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="min-w-0 rounded-xl border border-stroke bg-inset p-3">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-0.5 break-words font-semibold">{value}</p>
      {hint ? <p className="mt-0.5 break-words text-xs text-muted">{hint}</p> : null}
    </div>
  );
}

const VERDICT_TONE = {
  ok: "border-[color-mix(in_srgb,var(--success)_35%,transparent)] text-success",
  warning: "border-[color-mix(in_srgb,var(--warning)_40%,transparent)] text-warning",
  danger: "border-[color-mix(in_srgb,var(--danger)_38%,transparent)] text-danger",
} as const;

export function ResilienceDashboard() {
  const [data, setData] = useState<ResilienceData | null>(null);
  const [dropped, setDropped] = useState(0);
  const [failed, setFailed] = useState(false);
  const [checking, setChecking] = useState(true);

  const load = useCallback(async () => {
    setChecking(true);
    try {
      const value = await apiGetJson<unknown>("/account/ai-settings/resilience");
      const cleaned = cleanResilienceData(value);
      // A core section in the wrong shape is a failed check, not a
      // page of invented zeros — same honest state as a network error.
      if (!cleaned) throw new Error("unexpected shape");
      setData(cleaned.data);
      setDropped(cleaned.dropped);
      setFailed(false);
    } catch {
      setFailed(true);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  if (!data) {
    return (
      <section aria-label="AI resilience" className="panel space-y-3">
        {failed ? (
          <>
            <p role="alert" className="text-sm text-warning">
              Could not check provider resilience just now — that does not mean
              everything is fine, and no numbers are shown rather than made-up ones.
            </p>
            <button
              type="button"
              className="min-h-11 rounded-lg border border-stroke-2 px-3 text-sm disabled:opacity-50"
              disabled={checking}
              onClick={() => void load()}
            >
              {checking ? "Checking…" : "Try again"}
            </button>
          </>
        ) : (
          <p role="status" className="text-sm text-muted">Checking providers, quota and the generation queue…</p>
        )}
      </section>
    );
  }

  const verdict = resilienceVerdict(data);
  const { chain, quota, gateway } = data;
  const health = gateway.health;
  const queue = health.queue;
  const providers = providerRows(data.providers?.providers);
  const caches = cacheRows(data.ai_cache);
  const cacheDb = cacheDbRows(data.ai_cache);
  const checkedAgo = agoText(health.checked_at);
  const lastClaimed = agoText(health.last_claimed_at);
  const lastAnswered = agoText(health.last_answered_at);

  return (
    <div className="space-y-5">
      <section
        aria-label="Resilience summary"
        className={`panel border ${VERDICT_TONE[verdict.tone]}`}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="break-words font-semibold text-foreground">{verdict.headline}</h2>
            <p className="mt-1 break-words text-sm text-muted">{verdict.detail}</p>
            <p className="mt-1 text-xs text-muted">
              {checkedAgo ? `Checked ${checkedAgo}` : "Just checked"}
              {data.detail_available ? " · admin detail included" : ""}
            </p>
          </div>
          <button
            type="button"
            className="min-h-11 shrink-0 rounded-lg border border-stroke-2 px-3 text-sm disabled:opacity-50"
            disabled={checking}
            onClick={() => void load()}
          >
            {checking ? "Checking…" : "Check again"}
          </button>
        </div>
        {failed ? (
          <p role="alert" className="mt-2 text-sm text-warning">
            The latest check failed — the numbers below are from the previous
            successful check, not live.
          </p>
        ) : null}
        {dropped > 0 ? (
          <p role="alert" className="mt-2 text-sm text-warning">
            {droppedNote(dropped, "detail record")}{" "}
            <button type="button" className="underline" disabled={checking} onClick={() => void load()}>
              Try again
            </button>
          </p>
        ) : null}
      </section>

      <section aria-label="Provider fallback chain" className="panel space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="font-semibold">Provider chain</h2>
          <Link href="/account?tab=ai" className="inline-flex min-h-11 items-center text-sm underline underline-offset-2">
            AI provider settings
          </Link>
        </div>
        <p className="text-sm text-muted">
          Selection: {selectionLabel(chain.selection)} · one generation tries
          providers in this order, for up to {durationText(chain.chain_budget_s)} in total.
        </p>
        {chain.chain.length ? (
          <ol className="flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-stretch">
            {chain.chain.map((entry, index) => (
              <li key={`${entry.provider}-${index}`} className="flex min-w-0 items-stretch gap-2">
                {index > 0 ? (
                  <span aria-hidden="true" className="flex items-center text-muted">
                    <span className="sm:hidden">↓</span>
                    <span className="hidden sm:inline">→</span>
                  </span>
                ) : null}
                <div
                  className={`min-w-0 flex-1 rounded-xl border bg-inset p-3 sm:w-52 ${
                    entry.source === "none" ? "border-[color-mix(in_srgb,var(--danger)_38%,transparent)]" : "border-stroke"
                  }`}
                >
                  <p className="text-xs text-muted">
                    {index === 0 ? "First tried" : `Fallback ${index}`}
                  </p>
                  <p className="break-words font-semibold">{entry.label}</p>
                  <p className={`mt-0.5 break-words text-xs ${entry.source === "none" ? "text-danger" : "text-muted"}`}>
                    {sourceLabel(entry.source)}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">
                    {entry.timeout_s
                      ? `Gives up after ${durationText(entry.timeout_s)}`
                      : "No fixed timeout"}
                  </p>
                  {entry.cooldown_remaining_s ? (
                    <p className="mt-1 break-words text-xs text-warning">
                      Cooling down after a failure — tried last for about{" "}
                      {durationText(entry.cooldown_remaining_s)} more.
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p role="alert" className="text-sm text-danger">
            No provider is in the chain. Save your own key or choose the Muse
            gateway in AI provider settings.
          </p>
        )}
        <p className="break-words text-sm text-muted">{chain.note}</p>
      </section>

      <div className="space-y-3">
        <QuotaBar quota={quotaBarQuota(quota)} resilienceLink={false} />
        <section aria-label="Quota reset details" className="panel space-y-2">
          {[quota.text, quota.image].map((q) => (
            <div key={q.kind} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-sm">
              <span className="min-w-0 break-words">
                <span className="font-medium">{q.kind === "image" ? "Images" : "Text"}:</span>{" "}
                <span className={q.state === "exhausted" ? "text-danger" : q.state === "warning" ? "text-warning" : "text-muted"}>
                  {q.message}
                </span>
              </span>
              <span className="text-xs text-muted">{resetLine(q)}</span>
            </div>
          ))}
          <p className="text-xs text-muted">
            Up to {quota.generations_at_once} generation{quota.generations_at_once === 1 ? "" : "s"} can
            run at once on this account; extra requests wait or are asked to retry.
          </p>
        </section>
      </div>

      <section aria-label="Generation gateway" className="panel space-y-3">
        <h2 className="font-semibold">Generation gateway</h2>
        <p role="status" className={`text-sm font-medium ${health.status === "stale" ? "text-warning" : health.status === "idle" ? "text-success" : "text-muted"}`}>
          {GATEWAY_STATUS_LABELS[health.status] ?? health.status}
        </p>
        <p className="break-words text-sm text-muted">{health.message}</p>
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          <Stat label="Waiting" value={String(health.pending)} />
          <Stat label="Being made" value={String(health.processing)} />
          <Stat
            label="Your queue limit"
            value={`${gateway.limits.active_per_user} waiting`}
            hint={`${gateway.limits.generations_at_once_per_user} generations at a time`}
          />
          <Stat
            label="Wait limit"
            value={durationText(gateway.limits.wait_timeout_s)}
            hint="then a request stops safely; nothing is posted"
          />
          <Stat label="Images per batch" value={String(gateway.limits.images_per_batch)} />
          <Stat label="AI pictures per video" value={String(gateway.limits.art_images_per_video)} />
          <Stat label="Clips per video" value={String(gateway.limits.clips_per_video)} />
          <Stat label="Queue capacity (all accounts)" value={String(gateway.limits.active_total)} />
        </div>
        {health.detail_available ? (
          <p className="text-xs text-muted">
            {health.oldest_pending_age_s != null && health.pending
              ? `Oldest request has waited about ${durationText(health.oldest_pending_age_s)} · `
              : ""}
            {lastClaimed ? `last picked up ${lastClaimed}` : "nothing picked up yet"}
            {lastAnswered ? ` · last finished ${lastAnswered}` : ""}
          </p>
        ) : null}

        {queue ? (
          <div className="space-y-3 border-t border-stroke pt-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
              <span className="font-medium">Queue load (admin)</span>
              <span className={queue.capacity_state === "full" ? "text-danger" : queue.capacity_state === "busy" ? "text-warning" : "text-muted"}>
                {queue.active} of {queue.capacity} places used ({queue.utilization_pct}%)
                {queue.capacity_state === "full" ? " — full" : queue.capacity_state === "busy" ? " — busy" : ""}
              </span>
            </div>
            <Bar
              label="Gateway queue load"
              pct={queue.utilization_pct}
              tone={queue.capacity_state === "full" ? "bg-[var(--danger)]" : queue.capacity_state === "busy" ? "bg-[var(--warning)]" : "bg-[var(--success)]"}
              valueText={`${queue.active} of ${queue.capacity} queue places used`}
            />
            <div className="grid grid-cols-3 gap-2">
              {queueKindRows(queue).map((row) => (
                <Stat
                  key={row.kind}
                  label={row.label}
                  value={`${row.pending + row.processing} active`}
                  hint={`${row.pending} waiting · ${row.processing} being made`}
                />
              ))}
            </div>
            <p className="break-words text-sm text-muted">
              Last 24 hours: {queue.last_24h.finished.toLocaleString()} finished
              {queue.last_24h.sample_capped ? " (newest 1,000 counted)" : ""} · success{" "}
              {rateText(queue.last_24h.success_rate)}
              {outcomeRows(queue).map((row) => ` · ${row.label.toLowerCase()} ${row.count.toLocaleString()}`).join("")}
            </p>
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
              <Stat label="Typical finish time" value={durationText(queue.last_24h.turnaround_s.median)} hint={`${queue.last_24h.turnaround_s.samples.toLocaleString()} samples`} />
              <Stat label="Slow finish time (p95)" value={durationText(queue.last_24h.turnaround_s.p95)} />
              <Stat label="Typical wait to start" value={durationText(queue.last_24h.wait_to_claim_s.median)} hint={`${queue.last_24h.wait_to_claim_s.samples.toLocaleString()} samples`} />
              <Stat label="Slow wait to start (p95)" value={durationText(queue.last_24h.wait_to_claim_s.p95)} />
            </div>
          </div>
        ) : null}
      </section>

      {data.detail_available ? (
        <>
          <section aria-label="Provider attempt metrics" className="panel space-y-3">
            <h2 className="font-semibold">Provider attempts (admin)</h2>
            <p className="text-xs text-muted">
              Counted in this server process since it last restarted — other
              workers keep their own counts, and a restart resets these.
            </p>
            <ul className="space-y-2">
              {providers.map(({ name, metric, failures }) => (
                <li key={name} className="min-w-0 rounded-xl border border-stroke bg-inset p-3">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-medium">{metric.label}</span>
                    <span className="text-sm text-muted">
                      {metric.attempts
                        ? `${metric.attempts.toLocaleString()} attempts · ${rateText(metric.success_rate)} succeeded · typical reply ${latencyText(metric.avg_latency_ms)}`
                        : "No attempts yet in this process"}
                    </span>
                  </div>
                  {metric.attempts ? (
                    <div className="mt-2">
                      <Bar
                        label={`${metric.label} success rate`}
                        pct={(metric.success_rate ?? 0) * 100}
                        tone={(metric.success_rate ?? 0) >= 0.9 ? "bg-[var(--success)]" : (metric.success_rate ?? 0) >= 0.5 ? "bg-[var(--warning)]" : "bg-[var(--danger)]"}
                        valueText={`${metric.successes} of ${metric.attempts} attempts succeeded`}
                      />
                    </div>
                  ) : null}
                  {failures.length ? (
                    <p className="mt-2 break-words text-xs text-muted">
                      Failures:{" "}
                      {failures.map((f) => `${f.label.toLowerCase()} ×${f.count}${f.fallsBack ? " (next provider tried)" : " (reported, no fallback)"}`).join(" · ")}
                    </p>
                  ) : null}
                  {metric.cooldown_remaining_s ? (
                    <p className="mt-1 text-xs text-warning">
                      Cooling down — tried last for about {durationText(metric.cooldown_remaining_s)} more.
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>

          <section aria-label="AI cache metrics" className="panel space-y-3">
            <h2 className="font-semibold">AI cache (admin)</h2>
            {data.ai_cache && !data.ai_cache.enabled ? (
              <p role="alert" className="text-sm text-warning">
                The AI cache is turned off on this server, so repeated prompts
                are paid for again every time.
              </p>
            ) : null}
            <p className="text-sm text-muted">
              {(data.ai_cache?.calls_saved ?? 0).toLocaleString()} provider calls saved ·{" "}
              about {(data.ai_cache?.est_tokens_saved ?? 0).toLocaleString()} tokens saved
              (this process; stored totals below survive restarts).
            </p>
            <ul className="space-y-3">
              {caches.map(({ name, label, rate }) => (
                <li key={name} className="min-w-0">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                    <span className={name === "overall" ? "font-semibold" : "font-medium"}>{label}</span>
                    <span className="text-muted">
                      {rate.lookups
                        ? `${rateText(rate.hit_rate)} hit · ${rate.hits.toLocaleString()} hits of ${rate.lookups.toLocaleString()} lookups`
                        : "no lookups yet"}
                    </span>
                  </div>
                  {rate.lookups ? (
                    <div className="mt-1">
                      <Bar
                        label={`${label} cache hit rate`}
                        pct={(rate.hit_rate ?? 0) * 100}
                        tone="bg-[var(--info)]"
                        valueText={`${rate.hits} hits of ${rate.lookups} lookups`}
                      />
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
            {cacheDb.length ? (
              <div className="grid grid-cols-1 gap-2 border-t border-stroke pt-3 sm:grid-cols-2 lg:grid-cols-3">
                {cacheDb.map(({ name, label, ns }) => (
                  <Stat
                    key={name}
                    label={`${label} stored`}
                    value={`${ns.entries.toLocaleString()} entries`}
                    hint={`${ns.hits.toLocaleString()} hits · ${rateText(ns.entry_hit_share)} of entries ever used · ${ns.expired_entries.toLocaleString()} expired · about ${ns.est_tokens_saved.toLocaleString()} tokens saved`}
                  />
                ))}
              </div>
            ) : (
              <p className="text-sm text-muted">Nothing is stored in the cache yet.</p>
            )}
          </section>
        </>
      ) : (
        <section aria-label="Admin detail" className="panel">
          <h2 className="font-semibold">Server-wide detail</h2>
          <p className="mt-1 break-words text-sm text-muted">
            Provider attempt counts, queue load and cache hit rates describe
            every account&apos;s activity, so they are shown to admin sessions
            only. Your own chain, quota and gateway status above are complete.
          </p>
        </section>
      )}
    </div>
  );
}
