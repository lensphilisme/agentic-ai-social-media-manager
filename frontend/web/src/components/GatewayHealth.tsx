"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGetJson } from "@/lib/api";
import { bool, isRec, num, numOrNull, str } from "@/lib/api-shape";

/**
 * Wave 10-C: batch limits + generation-hook health, in plain language.
 * Numbers come from GET /gateway/limits (the enforcing backend code);
 * the fallbacks below mirror those same code constants so the copy is
 * still right if the check itself fails. Health comes from
 * GET /gateway/health — aggregate counts for every signed-in user;
 * detail fields (oldest wait, last pickup/finish times) are
 * admin-only on the backend, so they are optional here and the
 * panel simply omits them for regular users. Never prompt content.
 * When the check fails we say "could not check", never "all fine".
 */

export type GatewayLimits = {
  images_per_batch: number;
  art_images_per_video: number;
  clips_per_video: number;
  active_per_user: number;
  active_total: number;
  generations_at_once_per_user: number;
  wait_timeout_s: number;
};

const FALLBACK_LIMITS: GatewayLimits = {
  images_per_batch: 4,
  art_images_per_video: 6,
  clips_per_video: 24,
  active_per_user: 8,
  active_total: 20,
  generations_at_once_per_user: 2,
  wait_timeout_s: 240,
};

type GatewayHealth = {
  status: "idle" | "waiting" | "stale" | "unknown";
  message: string;
  pending: number;
  processing: number;
  checked_at: string;
  // Admin-only detail (absent for regular users / API keys).
  detail_available?: boolean;
  oldest_pending_age_s?: number | null;
  oldest_processing_age_s?: number | null;
  last_claimed_at?: string | null;
  last_answered_at?: string | null;
  last_activity_at?: string | null;
  stale_after_s?: number;
};

function useLimits(): GatewayLimits {
  const [limits, setLimits] = useState<GatewayLimits>(FALLBACK_LIMITS);
  useEffect(() => {
    let mounted = true;
    apiGetJson<unknown>("/gateway/limits")
      .then((value) => {
        // Wave 69: only real numbers override the fallbacks — an
        // object limit must never render as "[object Object]".
        if (!mounted || !isRec(value) || !isRec(value.limits)) return;
        const raw = value.limits;
        const pick = (key: keyof GatewayLimits) =>
          numOrNull(raw[key]) ?? FALLBACK_LIMITS[key];
        setLimits({
          images_per_batch: pick("images_per_batch"),
          art_images_per_video: pick("art_images_per_video"),
          clips_per_video: pick("clips_per_video"),
          active_per_user: pick("active_per_user"),
          active_total: pick("active_total"),
          generations_at_once_per_user: pick("generations_at_once_per_user"),
          wait_timeout_s: pick("wait_timeout_s"),
        });
      })
      .catch(() => { /* keep the code-mirroring fallbacks */ });
    return () => { mounted = false; };
  }, []);
  return limits;
}

/** One plain line of batch limits for Studio/agent generation screens. */
export function BatchLimitsNote({ kind }: { kind?: "image" | "video" }) {
  const limits = useLimits();
  const text = kind === "image"
    ? `Up to ${limits.images_per_batch} images in one batch. You can have up to ${limits.active_per_user} requests waiting at once.`
    : kind === "video"
      ? `One video can use up to ${limits.art_images_per_video} AI pictures and ${limits.clips_per_video} clips. You can have up to ${limits.active_per_user} requests waiting at once.`
      : `Up to ${limits.images_per_batch} images in one batch; one video can use up to ${limits.art_images_per_video} AI pictures and ${limits.clips_per_video} clips. You can have up to ${limits.active_per_user} requests waiting at once, with ${limits.generations_at_once_per_user} generations running at a time.`;
  return (
    <p className="text-xs text-muted">
      {text} Most requests finish in a few minutes. If one takes too long it stops
      safely and nothing is posted — wait a few minutes and try again.
    </p>
  );
}

function ago(iso: string | null): string | null {
  if (!iso || typeof iso !== "string") return null;
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return "just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} hr ago`;
  return `${Math.floor(hours / 24)} days ago`;
}

function ageText(seconds: number | null): string | null {
  if (seconds === null) return null;
  if (seconds < 60) return "under a minute";
  const minutes = Math.floor(seconds / 60);
  return minutes < 60 ? `about ${minutes} min` : `about ${Math.floor(minutes / 60)} hr`;
}

const STATUS_LABEL: Record<GatewayHealth["status"], string> = {
  idle: "Ready — nothing waiting",
  waiting: "Working — requests in progress",
  stale: "May be paused — requests waiting too long",
  unknown: "Not checked yet — no requests so far",
};

/** Account-page indicator: is generation actually being picked up? */
export function GatewayHealthPanel() {
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  const [checkFailed, setCheckFailed] = useState(false);
  const [checking, setChecking] = useState(true);

  const load = useCallback(async () => {
    setChecking(true);
    try {
      const value: unknown = await apiGetJson("/gateway/health");
      // Wave 69: wrong-shape health = "could not check" + Check
      // again, never STATUS_LABEL[object] / counts as objects.
      if (!isRec(value) || !isRec(value.health)) {
        throw new Error("health");
      }
      const h = value.health;
      const status = h.status === "idle" || h.status === "waiting"
        || h.status === "stale" ? h.status : "unknown";
      const when = (v: unknown) => (typeof v === "string" ? v : null);
      setHealth({
        status, message: str(h.message, "", 500),
        pending: num(h.pending), processing: num(h.processing),
        checked_at: str(h.checked_at, "", 100),
        detail_available: bool(h.detail_available),
        oldest_pending_age_s: numOrNull(h.oldest_pending_age_s),
        oldest_processing_age_s: numOrNull(h.oldest_processing_age_s),
        last_claimed_at: when(h.last_claimed_at),
        last_answered_at: when(h.last_answered_at),
        last_activity_at: when(h.last_activity_at),
        stale_after_s: numOrNull(h.stale_after_s) ?? undefined,
      });
      setCheckFailed(false);
    } catch {
      setHealth(null);
      setCheckFailed(true);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    const kickoff = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(kickoff);
  }, [load]);

  const tone = checkFailed || health?.status === "stale"
    ? "text-warning"
    : health?.status === "idle"
      ? "text-success"
      : "text-muted";
  const lastPickedUp = ago(health?.last_claimed_at ?? null);
  const lastAnswered = ago(health?.last_answered_at ?? null);
  const oldest = ageText(health?.oldest_pending_age_s ?? null);

  return (
    <div className="min-w-0 rounded-xl border border-stroke bg-inset p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">Generation pickup</h3>
        <button
          type="button"
          className="min-h-11 rounded-lg border border-stroke-2 px-3 text-sm disabled:opacity-50"
          disabled={checking}
          onClick={() => void load()}
        >
          {checking ? "Checking…" : "Check again"}
        </button>
      </div>
      {checkFailed ? (
        <p role="alert" className={`mt-1 text-sm ${tone}`}>
          We could not check whether generation is being picked up — that does not
          mean everything is fine. Try checking again in a moment.
        </p>
      ) : !health ? (
        <p role="status" className="mt-1 text-sm text-muted">Checking whether generation is being picked up…</p>
      ) : (
        <>
          <p role="status" className={`mt-1 text-sm font-medium ${tone}`}>{STATUS_LABEL[health.status]}</p>
          <p className="mt-1 break-words text-sm text-muted">{health.message}</p>
          <p className="mt-1 break-words text-sm text-muted">
            {health.pending} waiting · {health.processing} being made
            {health.detail_available && oldest && health.pending ? ` · oldest has waited ${oldest}` : ""}
            {health.detail_available
              ? lastPickedUp
                ? ` · last picked up ${lastPickedUp}`
                : " · nothing picked up yet"
              : ""}
            {health.detail_available && lastAnswered ? ` · last finished ${lastAnswered}` : ""}
          </p>
        </>
      )}
      <div className="mt-2">
        <BatchLimitsNote />
      </div>
    </div>
  );
}
