/**
 * Wave 38: pure view logic for the /resilience dashboard.
 *
 * Data comes from GET /account/ai-settings/resilience (Wave 36):
 * everyone's own provider chain + daily quota + aggregate gateway
 * health/limits, plus admin-only provider attempt metrics, gateway
 * queue metrics and AI-cache hit rates. Every rate here can be null
 * ("no data yet") and must never render as 0% — the backend is
 * deliberate about that and so is this file.
 */

import { asArr, bool, isRec, num, numOrNull, str } from "./api-shape";


export type ChainEntry = {
  provider: string;
  label: string;
  source: "gateway" | "saved_key" | "env_key" | "none" | string;
  timeout_s: number | null;
  cooldown_remaining_s: number | null;
};

export type QuotaKind = {
  kind: string;
  used: number;
  limit: number;
  remaining: number;
  pct_used: number;
  state: "ok" | "warning" | "exhausted" | string;
  day: string;
  timezone: string;
  resets_at: string;
  retry_after_s: number | null;
  message: string;
};

export type GatewayQueue = {
  by_kind: Record<string, { pending: number; processing: number }>;
  active: number;
  capacity: number;
  utilization_pct: number;
  capacity_state: "ok" | "busy" | "full" | string;
  last_24h: {
    outcomes: Record<string, number>;
    finished: number;
    success_rate: number | null;
    sample_capped: boolean;
    turnaround_s: { median: number | null; p95: number | null; samples: number };
    wait_to_claim_s: { median: number | null; p95: number | null; samples: number };
  };
};

export type GatewayHealth = {
  status: "idle" | "waiting" | "stale" | "unknown" | string;
  message: string;
  pending: number;
  processing: number;
  checked_at: string;
  detail_available?: boolean;
  oldest_pending_age_s?: number | null;
  oldest_processing_age_s?: number | null;
  last_claimed_at?: string | null;
  last_answered_at?: string | null;
  last_activity_at?: string | null;
  stale_after_s?: number;
  queue?: GatewayQueue;
};

export type GatewayLimits = {
  images_per_batch: number;
  art_images_per_video: number;
  clips_per_video: number;
  active_per_user: number;
  active_total: number;
  generations_at_once_per_user: number;
  wait_timeout_s: number;
  fairness_window?: number;
};

export type ProviderMetric = {
  label: string;
  attempts: number;
  successes: number;
  failures: number;
  success_rate: number | null;
  avg_latency_ms: number | null;
  failures_by_kind: Record<string, number>;
  last_failure_kind: string | null;
  last_attempt_at: string | null;
  cooldown_remaining_s: number | null;
  timeout_s: number | null;
};

export type HitRate = {
  hits: number;
  misses: number;
  lookups: number;
  hit_rate: number | null;
};

export type CacheNamespace = {
  entries: number;
  hits: number;
  est_tokens_saved: number;
  entries_with_hits: number;
  expired_entries: number;
  entry_hit_share: number | null;
};

export type AiCacheMetrics = {
  enabled: boolean;
  calls_saved?: number;
  est_tokens_saved?: number;
  generation_stores?: number;
  visual_stores?: number;
  hit_rates: Record<string, HitRate>;
  db?: Record<string, CacheNamespace>;
};

export type ResilienceData = {
  chain: {
    selection: string;
    configured: boolean;
    chain: ChainEntry[];
    fallback: boolean;
    chain_budget_s: number;
    note: string;
  };
  quota: { text: QuotaKind; image: QuotaKind; generations_at_once: number };
  gateway: { health: GatewayHealth; limits: GatewayLimits };
  detail_available: boolean;
  providers?: { scope: string; providers: Record<string, ProviderMetric>; chain_budget_s: number };
  ai_cache?: AiCacheMetrics;
};

/** Where a chain entry's credential comes from, in plain words. */
export function sourceLabel(source: string): string {
  switch (source) {
    case "gateway": return "Muse gateway — no key needed";
    case "saved_key": return "Your saved key";
    case "env_key": return "Server key";
    case "none": return "No key saved yet";
    default: return source.replace(/_/g, " ");
  }
}

export function selectionLabel(selection: string): string {
  if (selection === "env") return "Server default";
  if (selection === "muse") return "Muse gateway";
  return selection.charAt(0).toUpperCase() + selection.slice(1);
}

/** 45 -> "45s", 600 -> "10 min", 5400 -> "1 hr 30 min". */
export function durationText(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "—";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const minutes = Math.floor(s / 60);
  if (minutes < 60) return s % 60 ? `${minutes} min ${s % 60}s` : `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return minutes % 60 ? `${hours} hr ${minutes % 60} min` : `${hours} hr`;
}

export function latencyText(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "no data yet";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0)}s`;
}

/** A 0..1 rate as a percent; null stays "no data yet", never 0%. */
export function rateText(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) return "no data yet";
  const pct = rate * 100;
  if (pct >= 99.95 || pct === 0) return `${Math.round(pct)}%`;
  const oneDecimal = pct.toFixed(1);
  return `${oneDecimal.endsWith(".0") ? oneDecimal.slice(0, -2) : oneDecimal}%`;
}

export function clampPct(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.min(100, Math.max(0, value));
}

export function agoText(iso: string | null | undefined, now = Date.now()): string | null {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (!Number.isFinite(then)) return null;
  const seconds = Math.max(0, Math.floor((now - then) / 1000));
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} hr ago`;
  return `${Math.floor(seconds / 86400)} days ago`;
}

/** Plain labels for the Wave 36 failure kinds (provider_resilience). */
const FAILURE_KIND_LABELS: Record<string, string> = {
  auth: "Key rejected",
  quota: "Provider quota used up",
  rate_limit: "Rate-limited",
  timeout: "Timed out",
  connection: "Could not reach it",
  unavailable: "Temporarily unavailable",
  model_unavailable: "Model not available",
  invalid_response: "Unusable reply",
  bad_request: "Request refused",
  config: "Not configured",
  unknown: "Other failure",
};

/** Kinds where the next provider in the chain is tried automatically. */
const FALLBACK_KINDS = new Set([
  "quota", "rate_limit", "timeout", "connection", "unavailable",
  "model_unavailable", "invalid_response",
]);

export function failureKindLabel(kind: string): string {
  return FAILURE_KIND_LABELS[kind] ?? kind.replace(/_/g, " ");
}

export function failureFallsBack(kind: string): boolean {
  return FALLBACK_KINDS.has(kind);
}

export type Verdict = { tone: "ok" | "warning" | "danger"; headline: string; detail: string };

/**
 * One honest headline for the whole page, worst problem first:
 * nothing configured > quota exhausted > gateway stale/full >
 * first provider cooling down > quota warning > ready.
 */
export function resilienceVerdict(data: ResilienceData): Verdict {
  const { chain, quota, gateway } = data;
  if (!chain.configured || chain.chain.length === 0) {
    return {
      tone: "danger",
      headline: "No AI provider is ready",
      detail: "Generation will stop until a provider is set up in Account → AI provider.",
    };
  }
  const exhausted = [quota.text, quota.image].filter((q) => q.state === "exhausted");
  if (exhausted.length) {
    const kinds = exhausted.map((q) => (q.kind === "image" ? "image" : "text")).join(" and ");
    return {
      tone: "danger",
      headline: `Today's ${kinds} quota is used up`,
      detail: `It resets at midnight ${exhausted[0].timezone}. Anything already scheduled still publishes.`,
    };
  }
  if (gateway.health.status === "stale") {
    return {
      tone: "warning",
      headline: "Generation pickup may be paused",
      detail: chain.fallback
        ? "Gateway requests are waiting longer than usual; providers after the gateway in your chain can still answer."
        : "Gateway requests are waiting longer than usual and it is your only provider — check that your Muse agent is running.",
    };
  }
  if (gateway.health.queue?.capacity_state === "full") {
    return {
      tone: "warning",
      headline: "The generation queue is full",
      detail: "New gateway requests may be refused until some finish. Try again in a few minutes.",
    };
  }
  const first = chain.chain[0];
  if (first.cooldown_remaining_s) {
    return {
      tone: "warning",
      headline: `${first.label} is cooling down`,
      detail: chain.fallback
        ? `It failed recently, so the next provider is tried first for about ${durationText(first.cooldown_remaining_s)}.`
        : `It failed recently and is your only provider; generation may fail for about ${durationText(first.cooldown_remaining_s)}.`,
    };
  }
  const warning = [quota.text, quota.image].filter((q) => q.state === "warning");
  if (warning.length) {
    const kinds = warning.map((q) => (q.kind === "image" ? "image" : "text")).join(" and ");
    return {
      tone: "warning",
      headline: `Today's ${kinds} quota is nearly used up`,
      detail: "Generation still works, but plan the rest of today around what is left below.",
    };
  }
  return {
    tone: "ok",
    headline: chain.fallback
      ? `Ready — ${first.label} first, ${chain.chain.length - 1} fallback${chain.chain.length > 2 ? "s" : ""} behind it`
      : `Ready — ${first.label} is your provider`,
    detail: chain.fallback
      ? "If the first provider cannot answer, the next one is tried automatically."
      : "There is no fallback provider; if it cannot answer, generation stops with the reason.",
  };
}

/** Map the resilience quota onto the existing QuotaBar's prop shape. */
export function quotaBarQuota(quota: ResilienceData["quota"]) {
  return {
    scope: "account",
    day: quota.text.day,
    timezone: quota.text.timezone,
    text_used: quota.text.used,
    text_limit: quota.text.limit,
    image_used: quota.image.used,
    image_limit: quota.image.limit,
  };
}

/** "Resets Tue 12:00 AM America/New_York · in 5 hr 12 min" style line. */
export function resetLine(q: QuotaKind): string {
  let when = "";
  try {
    when = new Intl.DateTimeFormat(undefined, {
      weekday: "short", hour: "numeric", minute: "2-digit", timeZone: q.timezone,
    }).format(new Date(q.resets_at));
  } catch {
    when = q.resets_at;
  }
  const retry = q.retry_after_s ? ` · try again in about ${durationText(q.retry_after_s)}` : "";
  return `Resets ${when} (${q.timezone})${retry}`;
}

export type ProviderRow = {
  name: string;
  metric: ProviderMetric;
  failures: { kind: string; count: number; label: string; fallsBack: boolean }[];
};

/** Busiest providers first; idle ones last, alphabetical within a tier. */
export function providerRows(
  providers: Record<string, ProviderMetric> | undefined,
): ProviderRow[] {
  if (!providers) return [];
  return Object.entries(providers)
    .map(([name, metric]) => ({
      name,
      metric,
      failures: Object.entries(metric.failures_by_kind ?? {})
        .filter(([, count]) => count > 0)
        .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
        .map(([kind, count]) => ({
          kind, count, label: failureKindLabel(kind), fallsBack: failureFallsBack(kind),
        })),
    }))
    .sort((a, b) =>
      b.metric.attempts - a.metric.attempts || a.metric.label.localeCompare(b.metric.label));
}

const CACHE_LABELS: Record<string, string> = {
  skill_prompt: "Skill prompts",
  generation: "Generated text",
  visual: "Visuals",
  gateway_dedupe: "Gateway duplicates",
  overall: "All caches",
};

export function cacheLabel(name: string): string {
  return CACHE_LABELS[name] ?? name.replace(/_/g, " ");
}

/** Per-cache rows in a stable order, overall last (it is the total). */
export function cacheRows(cache: AiCacheMetrics | undefined) {
  if (!cache?.hit_rates) return [];
  const order = ["skill_prompt", "generation", "visual", "gateway_dedupe", "overall"];
  return order
    .filter((name) => cache.hit_rates[name])
    .map((name) => ({ name, label: cacheLabel(name), rate: cache.hit_rates[name] }));
}

export function cacheDbRows(cache: AiCacheMetrics | undefined) {
  if (!cache?.db) return [];
  return Object.entries(cache.db)
    .map(([name, ns]) => ({ name, label: cacheLabel(name), ns }))
    .sort((a, b) => b.ns.entries - a.ns.entries || a.name.localeCompare(b.name));
}

export function queueKindRows(queue: GatewayQueue | undefined) {
  if (!queue?.by_kind) return [];
  const order = ["text", "image", "video"];
  return order
    .filter((kind) => queue.by_kind[kind])
    .map((kind) => ({
      kind,
      label: kind === "text" ? "Text" : kind === "image" ? "Images" : "Video",
      pending: queue.by_kind[kind].pending,
      processing: queue.by_kind[kind].processing,
    }));
}

export function outcomeRows(queue: GatewayQueue | undefined) {
  if (!queue?.last_24h) return [];
  const labels: Record<string, string> = {
    done: "Finished", failed: "Failed", expired: "Timed out waiting",
  };
  return ["done", "failed", "expired"]
    .filter((status) => status in queue.last_24h.outcomes)
    .map((status) => ({
      status,
      label: labels[status] ?? status,
      count: queue.last_24h.outcomes[status],
    }));
}

export const GATEWAY_STATUS_LABELS: Record<string, string> = {
  idle: "Ready — nothing waiting",
  waiting: "Working — requests in progress",
  stale: "May be paused — requests waiting too long",
  unknown: "Not checked yet — no requests so far",
};

/**
 * Wave 66: shape guard for GET /account/ai-settings/resilience.
 * Core sections (chain / quota / gateway) that are missing or the
 * wrong type return null — the dashboard shows its honest
 * could-not-check state with retry instead of crashing or inventing
 * numbers. Bad admin-detail rows (one provider, one cache
 * namespace, a malformed queue) are dropped and counted; the rest
 * of the page still shows.
 */

const count = (v: unknown): number => Math.max(0, num(v, 0));

function cleanQuotaKind(v: unknown, kind: string): QuotaKind | null {
  if (!isRec(v)) return null;
  return {
    kind,
    used: count(v.used), limit: count(v.limit), remaining: count(v.remaining),
    pct_used: num(v.pct_used, 0),
    state: str(v.state, "ok", 40) || "ok",
    day: str(v.day, "", 40),
    timezone: str(v.timezone, "UTC", 80) || "UTC",
    resets_at: str(v.resets_at, "", 80),
    retry_after_s: numOrNull(v.retry_after_s),
    message: str(v.message, "", 500),
  };
}

function cleanQueue(v: unknown): GatewayQueue | undefined {
  if (!isRec(v) || !isRec(v.by_kind) || !isRec(v.last_24h)) return undefined;
  const byKind: GatewayQueue["by_kind"] = {};
  for (const [kind, row] of Object.entries(v.by_kind).slice(0, 10)) {
    if (isRec(row)) byKind[kind.slice(0, 40)] = { pending: count(row.pending), processing: count(row.processing) };
  }
  const last = v.last_24h;
  const span = (x: unknown) => isRec(x)
    ? { median: numOrNull(x.median), p95: numOrNull(x.p95), samples: count(x.samples) }
    : { median: null, p95: null, samples: 0 };
  const outcomes: Record<string, number> = {};
  if (isRec(last.outcomes)) {
    for (const [k, n] of Object.entries(last.outcomes).slice(0, 10)) outcomes[k.slice(0, 40)] = count(n);
  }
  return {
    by_kind: byKind,
    active: count(v.active), capacity: count(v.capacity),
    utilization_pct: num(v.utilization_pct, 0),
    capacity_state: str(v.capacity_state, "ok", 40) || "ok",
    last_24h: {
      outcomes, finished: count(last.finished),
      success_rate: numOrNull(last.success_rate),
      sample_capped: bool(last.sample_capped),
      turnaround_s: span(last.turnaround_s),
      wait_to_claim_s: span(last.wait_to_claim_s),
    },
  };
}

export function cleanResilienceData(
  raw: unknown,
): { data: ResilienceData; dropped: number } | null {
  if (!isRec(raw) || !isRec(raw.chain) || !isRec(raw.quota) || !isRec(raw.gateway)) return null;
  const chainRaw = raw.chain;
  const gatewayRaw = raw.gateway;
  if (!Array.isArray(chainRaw.chain) || !isRec(gatewayRaw.health) || !isRec(gatewayRaw.limits)) return null;
  const text = cleanQuotaKind(raw.quota.text, "text");
  const image = cleanQuotaKind(raw.quota.image, "image");
  if (!text || !image) return null;
  let dropped = 0;

  const chain: ChainEntry[] = [];
  for (const item of asArr(chainRaw.chain).slice(0, 20)) {
    if (!isRec(item) || !str(item.provider, "", 80)) { dropped += 1; continue; }
    chain.push({
      provider: str(item.provider, "", 80),
      label: str(item.label, str(item.provider, "Provider", 80), 200),
      source: str(item.source, "none", 40) || "none",
      timeout_s: numOrNull(item.timeout_s),
      cooldown_remaining_s: numOrNull(item.cooldown_remaining_s),
    });
  }

  const healthRaw = gatewayRaw.health;
  const queue = cleanQueue(healthRaw.queue);
  if (healthRaw.queue !== undefined && healthRaw.queue !== null && !queue) dropped += 1;
  const limitsRaw = gatewayRaw.limits;
  const limit = (k: string) => count(limitsRaw[k]);

  let providers: ResilienceData["providers"];
  if (isRec(raw.providers) && isRec(raw.providers.providers)) {
    const cleaned: Record<string, ProviderMetric> = {};
    for (const [name, metric] of Object.entries(raw.providers.providers).slice(0, 30)) {
      if (!isRec(metric)) { dropped += 1; continue; }
      const failures: Record<string, number> = {};
      if (isRec(metric.failures_by_kind)) {
        for (const [k, n] of Object.entries(metric.failures_by_kind).slice(0, 20)) {
          failures[k.slice(0, 60)] = count(n);
        }
      }
      cleaned[name.slice(0, 80)] = {
        label: str(metric.label, name, 200) || name,
        attempts: count(metric.attempts), successes: count(metric.successes),
        failures: count(metric.failures),
        success_rate: numOrNull(metric.success_rate),
        avg_latency_ms: numOrNull(metric.avg_latency_ms),
        failures_by_kind: failures,
        last_failure_kind: typeof metric.last_failure_kind === "string" ? metric.last_failure_kind.slice(0, 60) : null,
        last_attempt_at: typeof metric.last_attempt_at === "string" ? metric.last_attempt_at.slice(0, 80) : null,
        cooldown_remaining_s: numOrNull(metric.cooldown_remaining_s),
        timeout_s: numOrNull(metric.timeout_s),
      };
    }
    providers = {
      scope: str(raw.providers.scope, "", 80),
      providers: cleaned,
      chain_budget_s: num(raw.providers.chain_budget_s, 0),
    };
  } else if (raw.providers !== undefined && raw.providers !== null) dropped += 1;

  let aiCache: AiCacheMetrics | undefined;
  if (isRec(raw.ai_cache)) {
    const hitRates: Record<string, HitRate> = {};
    if (isRec(raw.ai_cache.hit_rates)) {
      for (const [name, rate] of Object.entries(raw.ai_cache.hit_rates).slice(0, 20)) {
        if (!isRec(rate)) { dropped += 1; continue; }
        hitRates[name.slice(0, 60)] = {
          hits: count(rate.hits), misses: count(rate.misses),
          lookups: count(rate.lookups), hit_rate: numOrNull(rate.hit_rate),
        };
      }
    }
    let db: Record<string, CacheNamespace> | undefined;
    if (isRec(raw.ai_cache.db)) {
      db = {};
      for (const [name, ns] of Object.entries(raw.ai_cache.db).slice(0, 20)) {
        if (!isRec(ns)) { dropped += 1; continue; }
        db[name.slice(0, 60)] = {
          entries: count(ns.entries), hits: count(ns.hits),
          est_tokens_saved: count(ns.est_tokens_saved),
          entries_with_hits: count(ns.entries_with_hits),
          expired_entries: count(ns.expired_entries),
          entry_hit_share: numOrNull(ns.entry_hit_share),
        };
      }
    }
    aiCache = {
      enabled: bool(raw.ai_cache.enabled),
      calls_saved: count(raw.ai_cache.calls_saved),
      est_tokens_saved: count(raw.ai_cache.est_tokens_saved),
      hit_rates: hitRates,
      db,
    };
  } else if (raw.ai_cache !== undefined && raw.ai_cache !== null) dropped += 1;

  return {
    dropped,
    data: {
      chain: {
        selection: str(chainRaw.selection, "unknown", 80) || "unknown",
        configured: bool(chainRaw.configured),
        chain,
        fallback: bool(chainRaw.fallback),
        chain_budget_s: num(chainRaw.chain_budget_s, 0),
        note: str(chainRaw.note, "", 1000),
      },
      quota: { text, image, generations_at_once: count(raw.quota.generations_at_once) },
      gateway: {
        health: {
          status: str(healthRaw.status, "unknown", 40) || "unknown",
          message: str(healthRaw.message, "", 1000),
          pending: count(healthRaw.pending),
          processing: count(healthRaw.processing),
          checked_at: str(healthRaw.checked_at, "", 80),
          detail_available: bool(healthRaw.detail_available),
          oldest_pending_age_s: numOrNull(healthRaw.oldest_pending_age_s),
          last_claimed_at: typeof healthRaw.last_claimed_at === "string" ? healthRaw.last_claimed_at.slice(0, 80) : null,
          last_answered_at: typeof healthRaw.last_answered_at === "string" ? healthRaw.last_answered_at.slice(0, 80) : null,
          queue,
        },
        limits: {
          images_per_batch: limit("images_per_batch"),
          art_images_per_video: limit("art_images_per_video"),
          clips_per_video: limit("clips_per_video"),
          active_per_user: limit("active_per_user"),
          active_total: limit("active_total"),
          generations_at_once_per_user: limit("generations_at_once_per_user"),
          wait_timeout_s: limit("wait_timeout_s"),
        },
      },
      detail_available: bool(raw.detail_available),
      providers,
      ai_cache: aiCache,
    },
  };
}

