"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";
import type { AgentQuota } from "@/lib/wave4";
import { isRec, num, str } from "@/lib/api-shape";

type Quota = AgentQuota;

function Meter({ label, used, limit }: { label: string; used: number; limit: number }) {
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 100;
  const tone = limit <= 0 || pct >= 100 ? "bg-[var(--danger)]" : pct >= 80 ? "bg-[var(--warning)]" : "bg-[var(--success)]";
  return (
    <div className="min-w-0 flex-1">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className="text-muted">
          {limit > 0 ? (
            <>
              {used} of {limit} used · {Math.max(0, limit - used)} left today
            </>
          ) : (
            <span className="text-danger">Daily limit is 0 — generation is blocked</span>
          )}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={`${label} daily quota`}
        aria-valuemin={0}
        aria-valuemax={limit > 0 ? limit : 0}
        aria-valuenow={Math.min(used, Math.max(limit, 0))}
        aria-valuetext={limit > 0 ? `${used} of ${limit} used` : "Daily limit is 0"}
        className="mt-1 h-2 overflow-hidden rounded-full bg-inset"
      >
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/**
 * Wave 28 quota visibility: today's account-wide generation use as
 * bars with what's left, instead of a buried per-agent text line.
 * Pass `quota` when the caller already fetched /agent-health;
 * otherwise it fetches quota_only (Wave 50) — not every agent's
 * health — itself. A failed check says so — it never
 * renders a made-up zero.
 */
export function QuotaBar({
  quota: provided,
  resilienceLink = true,
}: { quota?: Quota; resilienceLink?: boolean }) {
  const [fetched, setFetched] = useState<Quota | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (provided) return;
    let live = true;
    apiGetJson<unknown>("/agent-health?quota_only=true")
      .then((data) => {
        if (!live) return;
        // Wave 69: wrong-shape quota = "could not check", never a
        // made-up zero or an object rendered as a number.
        if (!isRec(data) || !isRec(data.quota)) { setFailed(true); return; }
        const q = data.quota;
        setFetched({
          text_used: num(q.text_used), text_limit: num(q.text_limit),
          image_used: num(q.image_used), image_limit: num(q.image_limit),
          day: str(q.day, "today", 30), timezone: str(q.timezone, "", 60),
          scope: str(q.scope, "account", 50),
        });
      })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [provided]);

  const quota = provided ?? fetched;
  return (
    <section aria-label="Daily generation quota" className="panel space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-semibold">Today&apos;s generation quota</h2>
        <span className="flex flex-wrap gap-x-4">
          {resilienceLink ? (
            <Link href="/resilience" className="inline-flex min-h-11 items-center text-sm underline underline-offset-2">
              Provider resilience
            </Link>
          ) : null}
          <Link href="/account" className="inline-flex min-h-11 items-center text-sm underline underline-offset-2">
            See limits
          </Link>
        </span>
      </div>
      {quota ? (
        <>
          <div className="flex flex-col gap-4 sm:flex-row">
            <Meter label="Text" used={quota.text_used} limit={quota.text_limit} />
            <Meter label="Images" used={quota.image_used} limit={quota.image_limit} />
          </div>
          <p className="text-xs text-muted">
            Account-wide for {quota.day} ({quota.timezone}); resets at midnight in that timezone.
          </p>
        </>
      ) : failed ? (
        <p role="alert" className="text-sm text-warning">
          Could not check today&apos;s quota just now — treat usage as unknown, not zero.{" "}
          <button type="button" className="underline" onClick={() => window.location.reload()}>Try again</button>
        </p>
      ) : (
        <p role="status" className="text-sm text-muted">Checking today&apos;s quota…</p>
      )}
    </section>
  );
}
