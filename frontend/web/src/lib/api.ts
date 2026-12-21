export type SessionUser = { id: number; email: string; is_admin: boolean; timezone: string; daily_text_limit: number; daily_image_limit: number };

/**
 * Wave 70: /auth/me shape guard (client + server share this).
 * A 200 with a drifted/partial body — proxy HTML parsed as JSON, an
 * older backend, a half-written row — used to become a phantom user:
 * `user.email` an object white-screened the panel layout, a missing
 * id sent `user_id=undefined` on every request, a truthy non-boolean
 * is_admin granted admin UI. Core identity (positive integer id +
 * plausible email) is required; everything else fails closed or
 * falls back (is_admin only literal true, timezone validated,
 * limits clamped). Null = malformed session: callers show an honest
 * error/signed-out state, never a crash loop. Guards are local
 * (not lib/api-shape) so this module, in every route's sync JS,
 * does not pull the row-cleaning helpers into the shared chunk.
 */
export function cleanSessionUser(raw: unknown): SessionUser | null {
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return null;
  const rec = raw as Record<string, unknown>;
  const id = typeof rec.id === "number" ? rec.id
    : typeof rec.id === "string" && rec.id.trim() ? Number(rec.id) : NaN;
  if (!Number.isInteger(id) || id <= 0) return null;
  const email = typeof rec.email === "string" ? rec.email.trim().slice(0, 320) : "";
  if (!email || !email.includes("@")) return null;
  let timezone = "America/New_York";
  if (typeof rec.timezone === "string" && rec.timezone.trim()) {
    const candidate = rec.timezone.trim().slice(0, 80);
    try {
      new Intl.DateTimeFormat("en-US", { timeZone: candidate });
      timezone = candidate;
    } catch { /* invalid zone name: keep the default, never crash Intl */ }
  }
  const limit = (v: unknown): number => {
    const n = typeof v === "number" ? v
      : typeof v === "string" && v.trim() ? Number(v) : NaN;
    return Number.isFinite(n) && n > 0 ? Math.floor(n) : 0;
  };
  return {
    id, email, timezone,
    is_admin: rec.is_admin === true,
    daily_text_limit: limit(rec.daily_text_limit),
    daily_image_limit: limit(rec.daily_image_limit),
  };
}

/** HTTP status carried on API errors so panels can tell a 403
 * (admin-only feature) from a load failure (Wave 70). */
export function apiErrorStatus(cause: unknown): number | null {
  if (cause && typeof cause === "object" && "status" in cause) {
    const status = (cause as { status: unknown }).status;
    if (typeof status === "number" && Number.isInteger(status)) return status;
  }
  return null;
}

export function apiStatusError(status: number, message: string): Error {
  const error = new Error(message) as Error & { status: number };
  error.status = status;
  return error;
}

/** Parse a 2xx body: empty = undefined (no-content writes), garbage
 * (proxy HTML on a 200) = one honest sentence, never a raw
 * SyntaxError shown to the user. */
export async function parseApiJson<T>(res: Response): Promise<T> {
  const text = await res.text();
  if (!text.trim()) return undefined as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new Error("The server sent an answer that could not be read. Try again in a moment.");
  }
}

// Keep private previews on the same origin so the browser sends its session.
export function apiBaseUrl() {
  return "/api/backend";
}

export function mediaPreviewUrl(value: string): string {
  if (typeof value !== "string" || !value) return "";
  try {
    const path = new URL(value, "https://preview.invalid").pathname;
    if (path.startsWith("/media-files/")) return `${apiBaseUrl()}${path}`;
  } catch { /* The image element will show its fallback. */ }
  return value;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));
/**
 * fetch() rejects with browser wording ("Failed to fetch", a timeout
 * DOMException) that callers display verbatim. Translate it once, here.
 * A caller-initiated abort is rethrown untouched so unmount/filter
 * cancellation stays silent. A timed-out write may still have run on
 * the server, so say so instead of inviting a duplicate retry.
 */
export function friendlyNetworkError(cause: unknown, method = "GET"): Error {
  if (cause instanceof Error && cause.name === "AbortError") return cause;
  if (cause instanceof Error && cause.name === "TimeoutError") {
    return new Error(method === "GET"
      ? "That took too long — the server may still be waking up. Wait a few seconds and try again."
      : "That took too long and may still finish. Check Activity before trying again, so nothing is sent twice.");
  }
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    return new Error("You are offline. Reconnect and try again — nothing was sent.");
  }
  return new Error("Could not reach the server. Check your connection and try again.");
}

/** True when the browser knows it has no connection (Wave 21). */
export function isOffline(): boolean {
  return typeof navigator !== "undefined" && navigator.onLine === false;
}

function notifyOffline() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("api-offline"));
}

/**
 * Wave 76: a 401 mid-work (session expired while a form was open) used
 * to surface only as a per-form "Sign in required" error with no way
 * back — the user had to find /login themselves and lost their place.
 * Signal it once so SessionExpiredBanner can say what happened and
 * offer sign-in with ?next= back to this exact view. Never on /login
 * itself, where a 401 is just a wrong password.
 */
function notifySessionExpired() {
  if (typeof window === "undefined") return;
  if (window.location.pathname === "/login") return;
  window.dispatchEvent(new Event("api-session-expired"));
}

/**
 * Wave 58 cold-start honesty: the free backend sleeps when idle and
 * takes ~40s to wake, so a request still pending after 4s is probably
 * waiting on that wake-up, not hung. Signal it once (components/
 * RateLimitToast SlowBackendBanner) so the user sees "waking up"
 * instead of a bare spinner, and signal again when it settles so the
 * banner clears. Background prefetches pass quiet=true — warming a
 * cache must never raise a banner.
 */
let slowSeq = 0;
export function trackSlow<T>(promise: Promise<T>, quiet = false): Promise<T> {
  if (quiet || typeof window === "undefined") return promise;
  const id = ++slowSeq;
  const timer = window.setTimeout(() => {
    window.dispatchEvent(new CustomEvent("api-slow", { detail: { id } }));
  }, 4000);
  return promise.finally(() => {
    window.clearTimeout(timer);
    window.dispatchEvent(new CustomEvent("api-slow-done", { detail: { id } }));
  });
}

/** Retry-After (seconds or HTTP date) → wait ms, capped so a hostile
 * or buggy header never parks the UI; null when absent/unparsable. */
export function retryAfterMs(header: string | null): number | null {
  if (!header) return null;
  const seconds = Number(header);
  const ms = Number.isFinite(seconds)
    ? seconds * 1000
    : Date.parse(header) - Date.now();
  if (!Number.isFinite(ms) || ms < 0) return null;
  return Math.min(ms, 10000);
}


/**
 * A 429 is a speed bump, not a logout (2026-12-12 mobile audit): reads
 * retry with backoff and a toast (components/RateLimitToast.tsx) tells
 * the user what is happening. Only a real 401 means "sign in required".
 */
function notifyRateLimited(retryMs?: number | null) {
  if (typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent("api-rate-limited", {
        detail: { retrySeconds: retryMs ? Math.ceil(retryMs / 1000) : null },
      }),
    );
  }
}

let currentUser: Promise<SessionUser> | null = null;
export function clearSessionCache() { currentUser = null; }

export async function getSessionUser(): Promise<SessionUser> { return sessionUser(); }

async function sessionUser(): Promise<SessionUser> {
  if (!currentUser) {
    // Wave 58: a network failure/timeout used to throw on the first
    // attempt — with a 15s cap that made every cold backend (~40s
    // wake) a false "could not verify" error. Retry those too, with
    // per-attempt caps whose cumulative budget outlasts the wake-up
    // (aborting an attempt does not cancel the wake itself).
    currentUser = trackSlow((async () => {
      const caps = [20000, 30000, 30000];
      for (let attempt = 0; ; attempt++) {
        let res: Response;
        try {
          res = await fetch("/api/backend/auth/me", { credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(caps[attempt]) });
        } catch (cause) {
          if (attempt >= caps.length - 1 || isOffline()) throw friendlyNetworkError(cause);
          await sleep(attempt === 0 ? 800 : 1600);
          continue;
        }
        if (res.ok) {
          // Wave 70: a malformed 200 is not a user. Retry (a proxy
          // blip can heal), then fail honestly — not "Sign in
          // required", which would loop a signed-in user to /login.
          const user = cleanSessionUser(await parseApiJson<unknown>(res).catch(() => null));
          if (user) return user;
          if (attempt >= caps.length - 1) {
            throw new Error("Could not verify your session — the server sent an unexpected answer. Try again in a moment.");
          }
          await sleep(attempt === 0 ? 800 : 2000);
          continue;
        }
        if (res.status === 401) notifySessionExpired();
        if (res.status === 401 || res.status === 403) throw apiStatusError(res.status, "Sign in required");
        if (attempt >= caps.length - 1) throw new Error("Could not verify your session — check your connection and retry.");
        if (res.status === 429) notifyRateLimited();
        await sleep(attempt === 0 ? 800 : 2000);
      }
    })()).catch((error: unknown) => { currentUser = null; throw error; });
  }
  return currentUser;
}


/**
 * Backend detail strings are written for developers as often as for
 * users ("Invalid agent_id", "missing platform_post_id", "orchestrator
 * run not found"). Pass through only details that already read like
 * plain language; map the rest to a clear next step (Wave 9 copy audit).
 */
const INVALID_DETAILS = "Some details were not valid. Check the form and try again.";
function plainDetail(detail: string): string | null {
  const text = detail.trim();
  if (!text || text.length > 240 || /[\n<{]/.test(text)) return null;
  if (/\bnot found\b/i.test(text)) {
    return "That could not be found — it may have been removed. Refresh and try again.";
  }
  if (/already replied/i.test(text)) return "That comment already has a reply.";
  // Generation timeouts/queue states (Wave 10-C): one plain wording with
  // retry guidance everywhere, whatever developer phrasing arrived.
  if (/timed out|timeout|took too long|expired before/i.test(text)) {
    return "That took too long and was stopped, so nothing was posted. Try again — if it happens twice, wait a few minutes before retrying.";
  }
  if (/queue full|too many requests are waiting|already have several requests waiting/i.test(text)) {
    return "Too many requests are waiting right now. Wait a few minutes and try again.";
  }
  if (/gateway (request )?(failed|disappeared)|temporarily unavailable/i.test(text)) {
    return "That did not finish — it may be temporarily unavailable. Nothing was posted. Try again in a few minutes.";
  }
  if (/^invalid [a-z_]+$/i.test(text) || /\bis required\b/i.test(text) && /_/.test(text)) {
    return INVALID_DETAILS;
  }
  // Developer vocabulary or field names never reach the user.
  if (/orchestrator|idempoten|guardrail|reconcile|ingest|quota|webhook|payload|endpoint|traceback|sql|database|cron|gateway|comma-separated|^(status|kind|decision) must be|platform_post_id|[a-z]+_[a-z_]+|must be '|needs a [a-z_]+|True|False|API \d+|https?:\/\//i.test(text)) {
    return null;
  }
  return text;
}

function plainValidationMsg(msg: string): string {
  const text = msg.replace(/^Value error,\s*/i, "").trim();
  if (/field required/i.test(text)) return "Fill in every required field and try again.";
  if (/^input should be/i.test(text) || /valid (integer|number|boolean|list|dictionary)/i.test(text)) {
    return INVALID_DETAILS;
  }
  return plainDetail(text) ?? INVALID_DETAILS;
}

/** Plain-language error from an API response — never raw JSON/paths. */
export function friendlyApiError(status: number, body: string): string {
  // Wave 76: a mid-work 401 is a session expiry, whatever terse detail
  // the server sent ("session expired" read as a form mistake). The
  // banner offers the way back; this says the same in the form. On
  // /login a 401 is a wrong password, so it keeps its own wording.
  if (
    status === 401 &&
    typeof window !== "undefined" &&
    window.location.pathname !== "/login"
  ) {
    return "Your session expired — sign in again to continue. Drafts autosaved on this device are kept.";
  }
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    const detail = parsed?.detail;
    if (typeof detail === "string") {
      const plain = plainDetail(detail);
      if (plain) return plain;
    }
    if (Array.isArray(detail)) {
      const first = detail.find((d) => d && typeof d === "object" && typeof (d as { msg?: unknown }).msg === "string") as { msg: string } | undefined;
      if (first) return plainValidationMsg(first.msg);
    }
    if (detail && typeof detail === "object") {
      const rec = detail as Record<string, unknown>;
      if (Array.isArray(rec.reasons) && rec.reasons.length) {
        const score = typeof rec.score === "number" ? `Quality score: ${rec.score}/100. ` : "";
        return score + rec.reasons.map((r) => plainDetail(String(r)) ?? "It did not pass the quality check.").join(" ");
      }
    }
  } catch { /* not JSON — fall through to the status message */ }
  if (status === 401 || status === 403) return "Sign in required, or you do not have access to that.";
  if (status === 404) return "That could not be found — it may have been removed.";
  if (status === 409) return "That changed while you were working. Refresh and try again.";
  if (status === 422) return INVALID_DETAILS;
  if (status >= 500) return "Something went wrong on our side. Try again in a moment.";
  return "That request could not be completed. Try again.";
}

export const WORKSPACE_KEY = "agentic-workspace-owner-id";
export function workspaceOwnerId(): number | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(WORKSPACE_KEY);
  const id = raw ? Number(raw) : NaN;
  return Number.isInteger(id) && id > 0 ? id : null;
}
export function setWorkspaceOwnerId(id: number | null) {
  if (typeof window === "undefined") return;
  // Wave 70: a malformed invite-accept answer must never store
  // "[object Object]" as the workspace — ignore anything that is
  // not a positive integer id (null still clears).
  if (id !== null && !(Number.isInteger(id) && id > 0)) return;
  if (id) window.localStorage.setItem(WORKSPACE_KEY, String(id));
  else window.localStorage.removeItem(WORKSPACE_KEY);
  // Mirror to a cookie so server-rendered pages (server-api.ts) act on
  // the same workspace — localStorage is invisible to SSR, which made
  // team workspaces show the actor's own data on server pages.
  document.cookie = id
    ? `${WORKSPACE_KEY}=${id}; path=/; max-age=${60 * 60 * 24 * 30}; samesite=lax`
    : `${WORKSPACE_KEY}=; path=/; max-age=0; samesite=lax`;
}

/**
 * Wave 21 request economy:
 * - Identical signal-less GETs in flight at once share one network
 *   request (header bell + notifications centre + dashboard widgets
 *   used to each fetch the same list on mount). Callers passing their
 *   own AbortSignal keep private requests — abort semantics differ.
 * - apiPrefetch() warms a GET the user is about to need (hover/idle);
 *   the next matching GET consumes it within 15s. No general TTL
 *   cache: a manual Refresh must always hit the network.
 * - Any write attempt drops prefetched reads, so a pre-mutation
 *   snapshot is never served after the mutation.
 */
const inFlightGets = new Map<string, Promise<unknown>>();
const prefetchedGets = new Map<string, { at: number; promise: Promise<unknown> }>();

function getKey(path: string): string {
  return `${workspaceOwnerId() ?? "self"}:${path}`;
}

export function apiPrefetch(path: string): void {
  if (typeof window === "undefined" || isOffline()) return;
  const key = getKey(path);
  if (inFlightGets.has(key) || prefetchedGets.has(key)) return;
  const promise = request(path, undefined, undefined, true).catch(() => undefined);
  prefetchedGets.set(key, { at: Date.now(), promise });
}

const inFlightWrites = new Map<string, Promise<unknown>>();

async function request<T>(path: string, init?: RequestInit, body?: unknown, quiet = false): Promise<T> {
  const method0 = (init?.method || "GET").toUpperCase();
  if (method0 !== "GET") {
    prefetchedGets.clear();
    // Wave 58 double-submit guard: an identical write already in
    // flight (double-click, Enter repeat, tap+click) shares the first
    // request instead of creating a duplicate key/webhook/post. Only
    // while in flight — a deliberate repeat after it settles sends
    // normally. Callers with their own AbortSignal keep private
    // requests, mirroring the GET rule below.
    if (!init?.signal && typeof window !== "undefined") {
      const key = `${workspaceOwnerId() ?? "self"}:${method0}:${path}:${JSON.stringify(body ?? null)}`;
      const existing = inFlightWrites.get(key);
      if (existing) return existing as Promise<T>;
      const promise = trackSlow(requestInner<T>(path, init, body), quiet).finally(() => {
        if (inFlightWrites.get(key) === promise) inFlightWrites.delete(key);
      });
      inFlightWrites.set(key, promise);
      return promise;
    }
    return trackSlow(requestInner<T>(path, init, body), quiet);
  }
  if (method0 === "GET" && !init?.signal && typeof window !== "undefined") {
    const key = getKey(path);
    const warmed = prefetchedGets.get(key);
    if (warmed && Date.now() - warmed.at < 15000) {
      prefetchedGets.delete(key);
      const value = await warmed.promise;
      if (value !== undefined) return value as T;
    } else if (warmed) {
      prefetchedGets.delete(key);
    }
    const existing = inFlightGets.get(key);
    if (existing) return existing as Promise<T>;
    const promise = trackSlow(requestInner<T>(path, init, body), quiet).finally(() => {
      if (inFlightGets.get(key) === promise) inFlightGets.delete(key);
    });
    inFlightGets.set(key, promise);
    return promise;
  }
  return trackSlow(requestInner<T>(path, init, body), quiet);
}

async function requestInner<T>(path: string, init?: RequestInit, body?: unknown): Promise<T> {
  const url = new URL(path.startsWith("/") ? path : `/${path}`, "http://internal");
  // Existing UI callers send a demo ID; derive actual ownership from the verified session.
  if (url.searchParams.has("user_id") || (body && typeof body === "object" && "user_id" in body)) {
    const user = await sessionUser();
    // Team workspace: act on the owner's data when one is selected.
    const effectiveId = workspaceOwnerId() ?? user.id;
    if (url.searchParams.has("user_id")) url.searchParams.set("user_id", String(effectiveId));
    if (body && typeof body === "object" && "user_id" in body) body = { ...body, user_id: effectiveId };
  }
  const method = (init?.method || "GET").toUpperCase();
  if (isOffline()) {
    notifyOffline();
    throw new Error("You are offline. Reconnect and try again — nothing was sent.");
  }
  for (let attempt = 0; ; attempt++) {
    // Every request times out instead of hanging forever. Writes (incl.
    // synchronous generation) are NEVER auto-retried — a timed-out or
    // 429'd POST may already have run server-side, and re-submitting
    // would duplicate the generation/post. Only idempotent GETs retry.
    // Wave 58: 30s killed reads before a cold backend (~40s wake)
    // could answer — a false error on the first load of the day.
    const timeout = AbortSignal.timeout(method === "GET" ? 60000 : 120000);
    const signal = init?.signal ? AbortSignal.any([init.signal, timeout]) : timeout;
    let res: Response;
    try {
      res = await fetch(`/api/backend${url.pathname}${url.search}`, {
        ...init, signal, credentials: "same-origin", cache: "no-store",
        headers: { "content-type": "application/json",
          ...(workspaceOwnerId() ? { "x-workspace-owner-id": String(workspaceOwnerId()) } : {}),
          ...(init?.headers || {}) },
        ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
      });
    } catch (cause) {
      if (init?.signal?.aborted) throw cause;
      // One retry for a plain connection failure on a read (flaky
      // mobile radio, proxy blip). Timeouts are not retried — the
      // server may just be slow and a second 30s wait helps nobody.
      const timedOut = cause instanceof Error && cause.name === "TimeoutError";
      if (method === "GET" && attempt === 0 && !timedOut && !isOffline()) {
        await sleep(600);
        continue;
      }
      if (isOffline()) notifyOffline();
      throw friendlyNetworkError(cause, method);
    }
    if (res.ok) return parseApiJson<T>(res);
    if (res.status === 401) { clearSessionCache(); notifySessionExpired(); }
    if (res.status === 429) {
      const wait = retryAfterMs(res.headers.get("retry-after"));
      notifyRateLimited(wait);
      // Retry idempotent reads only — never re-submit a write.
      // Honour Retry-After when the server sends one (capped).
      if (method === "GET" && attempt < 2) {
        await sleep(Math.max(wait ?? 0, attempt === 0 ? 800 : 2000));
        continue;
      }
      throw apiStatusError(429,
        wait
          ? `Too many requests — wait about ${Math.ceil(wait / 1000)} seconds and try again.`
          : "Too many requests — wait a moment and try again.",
      );
    }
    const text = await res.text().catch(() => "");
    throw apiStatusError(res.status, friendlyApiError(res.status, text));
  }
}

export const apiGetJson = <T>(path: string, init?: RequestInit) => request<T>(path, init);
export const apiPostJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "POST", ...init }, body);
export const apiPatchJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PATCH", ...init }, body);
export const apiPutJson = <T>(path: string, body: unknown, init?: RequestInit) => request<T>(path, { method: "PUT", ...init }, body);
export const apiDeleteJson = <T>(path: string, init?: RequestInit) => request<T>(path, { method: "DELETE", ...init });

/** Download a file endpoint (weekly report export) with session + workspace. */
export async function apiDownload(path: string, filename: string): Promise<void> {
  // Wave 58: downloads bypassed every guard the JSON path has — no
  // offline check, no timeout (a cold backend hung the click forever
  // with no feedback), no waking-up signal.
  if (isOffline()) {
    notifyOffline();
    throw new Error("You are offline. Reconnect and try again — nothing was sent.");
  }
  const res = await trackSlow(fetch(`/api/backend${path}`, {
    credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(120000),
    headers: workspaceOwnerId() ? { "x-workspace-owner-id": String(workspaceOwnerId()) } : {},
  })).catch((cause: unknown) => { throw friendlyNetworkError(cause); });
  if (!res.ok) throw apiStatusError(res.status, friendlyApiError(res.status, await res.text().catch(() => "")));
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
